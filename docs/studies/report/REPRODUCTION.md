# Verify the autonomous study

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

Use the [locked installation](../../DEVELOPMENT.md#install) and a full Git checkout with the original history. No command below contacts a model. The first stages can run without a GPU. Simulator replays need the registered hardware and drivers. Generated Python source in any journal is untrusted data. Only the isolated evaluator should run it.

The [preflight review](../../PREFLIGHT.md), [registration](../../../studies/study/registration.json), [collection procedure](../../src/collection/README.md) and [incident history](../study/DEVIATIONS.md) describe what the experiment measures. The amended audit retains the registered journal, decisions and inference. [Amendment 1](../../../src/collection/amendment.py) checks differing lengths at runtime limits against the exact common physical trajectory. Running the historical unamended auditor on these data will stop at the second shared founder.

## Start here

The [paper](final.pdf), [study explorer](results/index.html), [paired peg replays](refit/index.html), [validation choices](race/index.html) and [next experiments](IMPROVEMENTS.md) open locally. For an offline audit after installing the dependencies, run the following at the project root.

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
uv run --locked --offline python -m report.release
uv run --locked --offline python -m report.release --full
```

The first command after the export checks the registration, all registered estimates, the [retry audit](REPAIRS.md), video files, paired interventions, allocation decisions, static links in the five offline viewers and compressed archive parts. The second includes these checks and restores missing journals into the ignored `runs/` directory. It verifies existing journals against the parts in place and refuses to replace conflicting files. Start with a full clone when testing the published release. Reserve 35 GB of free space for the restoration and intermediate files. The [verifier](../../../studies/report/release.py) removes the model key from each child environment. Neither mode runs a policy, simulator or language model. The deeper check validates the archived repeatability evidence. It does not produce new executions.

The commands below show the components separately. Each `restore` command assumes its destination is absent. Skip individual restore steps after `--full`. Keep output paths for new copies distinct from existing work. For a live simulator verification, use the separate replay commands below.

## What can be verified independently?

| Evidence | Check | Limit |
|---|---|---|
| Registration and Git history | Regenerate the schedule, hashes, prompt versions, splits, budgets and source revision. Verify publication order. | Requires the initial commits. A snapshot of the final tree cannot establish timing. |
| Assignment tables | Reconstruct scores, choices, areas, the 40 paired estimates and 10,000 resamples per contrast from CSVs. Check calls, actions and example selection. | The [second calculation](../../../studies/report/check_main.py) does not reconstruct the execution transcripts. |
| Journal archives | Check the part hashes, file counts, extracted byte hashes and a strict path allowlist. Check every journal entry, accepted source and stage seal and link the selection to its original commit. | This checks recorded evidence. It cannot certify the provider's weights or the physical trajectory independent of replay. |
| Motion replay | Execute the recorded source through the original worker and compare actions and states. Replay the saved actions and verify the outcome before rendering. | A worker that exhausted a time limit can exit at a different action. Each such example is identified. |
| Supplementary ranking | Recompute the alternative choices using only the search record. Check the separate development journal and paired summary. | The choice among frozen programs cannot answer what evolution would have proposed after a different parent choice. |

## Offline statistical check

`report/results/registered` contains the frozen [tables and plots](../../../studies/study/tables.py), `report/results/diagnostics` the descriptive analyses and `report/results/videos` the prespecified examples. Run at the repository root.

```bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
uv run --locked python -m study verify --history
uv run --locked python -m report.check_main report/results/registered
uv run --locked python -m report.main_videos report/results/videos --verify report/results/registered
uv run --locked python -m report.bundle verify report/results/evidence
```

The result of `report.check_main` includes every task and the equal-weight mean, five ordered contrasts and two outcomes. It computes the areas directly from two checkpoints, applies the later available tie rule, verifies each recorded test source, and reproduces the matched resampling stream from the seed. [Tests](../../../tests/test_main_analysis.py) also use known synthetic effects.

## Reconstruct all decisions

Use a fresh checkout for restoration. If the original journal already exists, skip restore and add `--against runs/autonomous-v1` to the archive verification. The [archive tool](../../../studies/report/bundle.py) refuses to overwrite an existing journal. Each part is a normal tar.xz file. The indexes bind part names and compressed bytes, uncompressed content digests, the collection manifest and the relevant stage seal. Restore to a new directory only. Never invoke paid search again to replace missing evidence.

```bash
uv run --locked python -m report.bundle restore report/results/evidence runs/autonomous-v1
uv run --locked python -m collection.amendment audit
uv run --locked python -m collection.verify
uv run --locked python -m report.diagnostics runs/diagnostics-copy --registered runs/registered-copy
diff -qr report/results/registered runs/registered-copy
diff -qr report/results/diagnostics runs/diagnostics-copy
uv run --locked python -m report.rank_plan verify
```

The [dispatch checker](../../../src/collection/verify.py) separately verifies the supplementary reservations and completed episodes. It reports discarded work in interrupted batches. In the main seal, `episodes` counts the serially accepted episode records, including completed trials of a proposal interrupted later. An interrupted proposal cannot enter the archive. A later scene that finished in parallel after the first missing result has no effect on the search. Its physical work is listed in `diagnostics.json` under `incomplete_batches`. No known duration can recover all work inside a failed process.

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

The [renderer](../../../studies/report/main_videos.py) chooses examples using the registered trial order. It reads the 18 method/task/outcome cells, including missing examples. Video frames consist of a spectator view on the left and the two policy camera views on the right. Every movie has one reset frame plus one per accepted command. The source and a checksum are saved next to it.

```bash
uv run --locked python -m report.main_videos runs/replay-videos
uv run --locked python -m report.main_videos runs/replay-videos --verify report/results/registered
```

The strict replay command `uv run --locked python -m collection.amendment replay --all` requires a full trajectory match even on censored episodes. Its first divergence stops the check. The video's action-only verification always checks every saved state and the native result. Replayed trials never earn credit.

## Original publication commands

These are production commands, separate from verification. Pack a stage only after its seal and audit. Archives never include the local environment, lock files or temporary files. Collect [the additional development pairs](../../../studies/report/rank_eval.py) only once, after the official estimates are available and the program choices have been frozen.

```bash
uv run --locked python -m report.bundle pack search report/results/evidence
uv run --locked python -m report.bundle pack validation report/results/evidence
uv run --locked python -m report.bundle pack test report/results/evidence
uv run --locked python -m report.diagnostics runs/main-diagnostics --registered runs/main-report --videos runs/main-videos
uv run --locked python -m report.rank_eval run --registered runs/main-report
uv run --locked python -m report.rank_eval export --registered runs/main-report --output runs/leader-results
uv run --locked python -m report.bundle pack development report/ranking/evidence --root runs/leader-check-v1
```

For the actual collection we wrote the archive parts under ignored paths in `runs/` and copied the verified files into the publication tree. The registration requires a clean checkout before live work. Keep unpublished archives in a separate checkout or ignored working directory until publication. Never let a regenerated figure, video or analysis overwrite the original journals.

## Inspect the original programs

The [reader](../../../studies/report/explorer.py) uses the [template](../../../studies/report/explorer.html), registered tables, diagnostic tables, [measured peg motions](results/mechanics/layouts.csv), replays, supplementary development results and restored journal. Its local HTML file contains the program text for every retained executable source. It can be opened without a server or a network connection. Keep the videos and linked files beside it. In the paired search view, choose a slot and expand its evidence to see the action outcomes, changes, diagnoses, body and driver. The [single geometry switch](results/index.html?task=peg&pair=CB&run=6&slot=5) opens both sets of slot details. For each of the 407 placement-eligible peg edits the first request displays motion measurements from its parent and last attempt, which may include retries. The ordinary evidence table above it always shows the current slot. Executable text in the page is displayed as data. Use the existing isolated worker for execution.

Verify the published page after restoring the journal. Drop `--verify` to build a copy in a new results directory.

```bash
uv run --locked python -m report.explorer report/results --ranking report/ranking/results --verify
```

## Did a change to the grasp move the robot's hand?

This [diagnostic replay](../../../studies/report/peg_edits.py) was specified during search, after the [two initial interruptions](../study/DEVIATIONS.md) and before validation. It uses no test or validation data. Run it after collection on the restored search archive. It cannot change a choice or rescue a failed action.

- Include every eligible peg decision in A, B, C and D. Count a decision once, and use the result of its final consecutive repair attempt if there was one. Preserve repeated parents and rejected proposals. For each scene read the actual reachable offset shown in the parent feedback when that layout voted for a switch.
- Replay distinct recorded action streams for parents and children from complete batches, checking the reset, all state digests, milestones and outcome. No policy or model is queried. Episodes with runtime errors can supply a prior lift but cannot supply a complete distance or contact comparison. Incomplete batches and absent children cannot receive credit for approaching the target.
- Use the [earlier lift measurement](../experiments/GRIP_AUDIT.md) to project the tool center along the peg toward the orange tip at the first simulator-confirmed lift. Divide by the actual half length. For each edit take the median signed change on layouts where both programs lifted. Changes of at least 0.40 half lengths count toward white (negative) or orange (positive). Keep smaller changes and missing paired lifts separate. The direction is descriptive. It cannot show intent, and a directional change can overshoot the proposed location.
- Compare the [minimum distance to native success](../../../studies/report/approach.py) and [fixture contacts](../../../benchmarks/repair_pilot.py) on pairs of complete trials. A smaller gap can still be a failure. A lack of contact can mean the robot never got close. Count repeated uses of a parent explicitly. These measurements do not identify a causal effect of permission because histories and eligibility can diverge.

The offline check reconstructs the tables from the saved private measurements. A new measurement requires the original simulation setup. Neither route generates code.

```bash
uv run --locked python -m report.peg_edits report/results/mechanics --verify
uv run --locked python -m report.peg_edits runs/mechanics-copy
diff -qr report/results/mechanics runs/mechanics-copy
```

## What can the wrist camera tell the agent at placement?

The [signal audit](PEG_SIGNAL.md) covers every parent of a phase-only peg placement request. It uses the public frame before the first placement command. It compares two estimates against physical measurements taken after the actions were fixed. Read the [comparison and repeated-motion sensitivity](PEG_RESULTS.md), [per-parent results](../../../studies/report/results/peg-signal/parents.csv) and [full breakdown](../../../studies/report/results/peg-signal/summary.json).

Use the first command for the offline check with the restored journal. The other commands require the simulator. The CSVs exclude timing so they can be compared directly.

```bash
uv run --locked python -m report.peg_signal report/results/peg-signal --verify
uv run --locked python -m report.peg_signal runs/signal-copy --cache runs/signal-cache
diff -u report/results/peg-signal/layouts.csv runs/signal-copy/layouts.csv
```

## Did the frame stay in the gripper?

The [measurement plan](TOOL_LIFTS.md) and [results](TOOL_RESULTS.md) cover every native frame lift during ToolHang search. The [replay](../../../studies/report/tool_lifts.py) checks the original observations at reset, physical state after every action, public diagnosis and task outcome. Native positions measure retention and the distance from the tip to the offset stand tube. The code cross-checks the four wall tops against the rotated design offset. A [simulator test](../../../tests/test_tool_lifts.py) also checks the visual rim.

After restoring the main journal, recompute summaries from the [released measurements](../../../studies/report/results/tool-lifts/summary.json) without the GPU.

```bash
uv run --locked python -m report.tool_lifts report/results/tool-lifts --verify
```

To measure the streams again, replay the fixed actions with a fresh cache. Timings can differ. The auxiliary probes do not write to the original journals.

```bash
uv run --locked python -m report.tool_lifts runs/frames-copy --cache runs/frames-cache
diff -u report/results/tool-lifts/streams.csv runs/frames-copy/streams.csv
```

## Does the progress cue identify the right object?

We fixed the [signal comparison](cues/README.md) after measuring lifts and counting generic monitor events in the search journal. [Tentative motion](../../../studies/report/frame_cues.py) requires a pair of checks using the same grip. The first public cue and first native lift are different timestamps. The [replay check](../../../studies/report/cue_replay.py) compares both, keeps unsuccessful pickups and verifies the original progress monitor on each stream. The [ranking rule](../../../studies/report/cue_eval.py) counts cues on valid search episodes only. The [interactive timeline](cues/index.html) links every positive stream back to the original measurements. The [five example clips](cues/CASES.md) show extremes chosen after observing the main search. The generator replays the saved commands on the original layouts without running another policy.

Run `uv run --locked python -m report.check_cues` to count the signals and reconstruct the paired results from the compressed tick samples and the public tables. The viewer command also runs [this independent calculation](../../../studies/report/check_cues.py) and checks the clocks, video hashes, sources and second measurement of each lift.

After restoring the main journal, the following commands reproduce the search ranking and verify all new panel outcomes from archived observations. The last command also runs the search check. These steps require no simulator.

```bash
uv run --locked python -m report.cue_view --verify
uv run --locked python -m report.cue_cases report/cues/videos --verify
uv run --locked python -m report.cue_plan verify
uv run --locked python -m report.cue_eval search --verify --output report/cues/search
uv run --locked python -m report.bundle restore report/cues/evidence runs/frame-cues-v1 --development
uv run --locked python -m report.cue_eval panel --verify --output report/cues/results
```

The original collection first ran `uv run --locked python -m report.cue_eval search --cache runs/cue-search-cache --output runs/cue-search` and published the search measurements and choices together. Only then did `uv run --locked python -m report.cue_eval run` execute each distinct program on the new development panel. The separate replay used `uv run --locked python -m report.cue_eval panel --cache runs/cue-panel-cache --output runs/cue-results`. A new measurement needs its own output path and cache. Replaying a trajectory never grants another execution to a failed policy. Render the examples with `uv run --locked python -m report.cue_cases runs/cue-videos` in a clean checkout after restoring the main journal. The archive command is `uv run --locked python -m report.bundle pack development report/cues/evidence --root runs/frame-cues-v1`.

## Separate missing capability from rare activation

The [program coverage analysis](../../../studies/report/bottlenecks.py) asks how often a search generated any eligible program, found a repeated lift or arrival, and eventually produced native success. A column maximum always refers to one evaluated program. The best program may differ across columns, so do not sum them or infer a sequence from them. Trial records of proposals that never entered the pool of evaluated programs are excluded here and remain in the full accounting. This extra descriptive calculation was specified while the main search was running. The primary comparison still includes every assigned search.

The `activation` section shows how far a more successful intervention could move the overall C minus B estimate if it were confined to the same set of searches. In the 60 primary task pairs, a five-point gain requires 300 net additional wins. Count the pairs in which the first difference was permission, and separately those in which C ever redirected. For each set, hold B and all other C outcomes fixed. Divide the number of remaining C failures in the set by all 6,000 C assignments. Add that proportion in percentage points to the observed effect to get `upper_total_pp`. The maximum contribution of the set alone (`upper_contribution_pp`) compares perfect C outcomes there with B's actual wins, again using the full denominator. Task-specific bounds use their own denominators.

Perfect performance here is an arithmetic extreme. It assumes neither that a fix is possible nor that activating in different searches would preserve these histories. There is no new controller, selection or statistical test in this calculation.

```bash
uv run --locked python -m report.bottlenecks runs/bottlenecks-copy \
  --registered report/results/registered --diagnostics report/results/diagnostics
diff -qr report/results/bottlenecks runs/bottlenecks-copy
```

## How often does the same code do the same thing twice?

We specified the [repeatability checks](../../../studies/report/repeatability.py) during search, after the second graphics incident, with no validation or test results. Neither check issues model requests or changes an outcome, program or selection. The checks examine different sources of variation.

1. With the scored journal restored, group **all** recorded executions by stage, task, policy hash and scene. Within each group compare every pair. This includes shared proposals, repeated checkpoint leaders and identical selected programs across methods. Count groups as well as pairs because a policy used by several arms can appear many times. A group is mixed if its native outcomes disagree. Search includes recorded prefixes from interrupted batches. Exclude discarded and missing executions.
2. In a separate serial verification after scoring, replay **one** held-out case per selected program slot, at most 325 runs. Before any validation, fix Python `Random(2026121501)` and shuffle the test layouts once per task in peg, kits, ToolHang order. For repetition `r` use element `r − 1` of that task's shuffled list for all five methods. Never fill in a lost or empty assignment. Run every available selected source separately in the isolated worker, retaining the new traces in `traces.json.xz`. These new measurements are for repeatability only. Never spend the study budget again or replace an earlier score.

Use the [full trajectory comparison](../../../studies/report/replay.py) excluding recorded times and pre-normalization sensor rounding. Report exact matches, differences that pass [Amendment 1](../../../src/collection/amendment.py) and unexplained differences separately. For any disagreement, check whether success changed. The repeated-program comparison sees only programs that recur. The serial check samples one layout from each job. Neither guarantees exact regeneration of hosted replies or reproducibility on different hardware.

```bash
uv run --locked python -m report.repeatability overlap runs/overlap-copy --registered report/results/registered
diff -qr report/results/overlap runs/overlap-copy
uv run --locked python -m report.repeatability verify report/results/serial --registered report/results/registered
```

To execute the serial sample on the GPU, use `uv run --locked python -m report.repeatability serial runs/serial-copy --registered report/results/registered`. Check the classification and native outcomes in `summary.csv`. Elapsed times and worker cutoffs can differ from the published verification.

## How much could missing work matter?

We added a [sensitivity analysis](../../../studies/report/interruptions.py) during search, after four graphics interruptions and before validation. Keep the primary results and all denominators unchanged. The supplementary table shows extreme values of each comparison under four nested assumptions. It is an accounting check on these samples. None of the ranges is a confidence interval or a prediction of what a retry would achieve.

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

The [dispatch check](../../../studies/report/dispatch.py) uses a five-batch window chosen after observing graphics interruptions during search. The window and code were recorded before validation. Use it after the full dispatch audit. Sort by the registered job, numeric proposal or checkpoint and within-panel order. This also works when extraction has changed file times. Start the count at one on a task or stage change and after each incomplete batch. Count actual batches of up to eight scenes, skipping proposals without a dispatch. Show how many stretches reached each window and how many batches had no completion receipt. Separately count missing worker records. A receipt can be missing even if all its records are present.

Report validation and test separately. The tasks, episode durations, resets and sequence of layouts differ across stages. An interruption itself creates another early window. Batch fractions are descriptions of this particular machine and schedule. They cannot establish a cause, a per-scene error probability or independence from the policies.

```bash
uv run --locked python -m report.dispatch runs/dispatch-copy
diff -qr report/results/dispatch runs/dispatch-copy
```

## Can two development frames warn about an execution failure?

This [follow-up](../../../studies/report/frame_check.py) was designed while validation ran. It arose from inspecting the sealed search failures. We saw failures on lines that read the kit yaw symmetry or passed an output field as an input to a ToolHang helper. The comparison is exploratory and retrospective. It uses no official validation or test data, evaluates no physical episode, calls no model and cannot change the measured outcomes.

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

The [comparison plan](FRAMES.md) and its command records were frozen before examining test results. The [transfer calculation](../../../studies/report/frame_transfer.py) only joins tables and looks up the earlier warnings for each source. It reads no image or simulator state. A description by unique source uses the first registered job for that source. The job summary also includes later uses of the same program. Neither view changes the primary denominator.

```bash
uv run --locked python -m report.frame_transfer runs/frame-transfer-copy \
  --registered report/results/registered --diagnostics report/results/diagnostics
diff -qr report/results/frame-transfer runs/frame-transfer-copy
```

## Check the choice of a backup for missing kit targets

The [routing plan](routing/README.md) fixes the 150 job pairs and 80 development boards. The [collector](../../../studies/report/route_eval.py) shares the development panel runner with the leader comparison and writes a separate archive. It requires the main study's sealed estimates and original program sources. The choice of program on each layout uses the stored RGB-D reset and the [public vision helper](../../../src/evaluator/vision/kits.py). Neither approach obtains a second action attempt.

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

The [independent replication](../../../studies/report/replica.py) extends the overlap and serial checks. We specified it during test collection after the first lost test scene and before examining test outcomes. It is an engineering check using the recorded programs. It does not create another scored sample, grant credit after a timing limit or reconstruct unpublished provider weights.

Within each stage, group the original executions by task, program hash and scene. Preserve all records, even the accepted prefix of an interrupted proposal. Never fill an assignment without a scored record. For each distinct input use a fresh isolated worker and a matched reset. Use the same observer settings for search. Up to eight verifications of the same task and stage can run at once. Compare the resulting trajectory to **every** original record in its group. The number of re-executions is thus smaller than the number of comparisons.

The [fingerprint](../../../studies/report/replay.py) includes actions, state digests, public input hash, task events, success, failures, policy identity and diagnostics. It excludes elapsed time and the raw capture fields before public frame matching. For differences, separately count exact common prefixes ending at a resource limit under [Amendment 1](../../../src/collection/amendment.py), other mismatches and changed native outcomes. Preserve all such comparisons even if another member of the group is an exact match.

**All 67,735 native results matched.** The [verification record](../../../studies/report/results/replica/summary.json) covers 33,439 distinct inputs and 6,948,022 new actions over 4.82 active hours. Matching the saved public reset required rounding in 75 inputs. The 67,379 exact comparisons include every peg record. All 356 exceptions met the runtime rule. These involved 214 distinct inputs. The 236 kit and 120 ToolHang differences include 102 cases where the original reached its horizon and the new worker exited earlier. In the other 254 cases both workers exited with an error. The original timing and failure categories remain part of the evidence. A change in the failure signal could affect subsequent edits in a new search.

**Which model inputs were exposed?** In search, 158 differing executions occurred in 46 proposal slots across 25 jobs. We matched a slot to each subsequent request that showed its trial results, using the [anchor retained across repairs](../../../src/search/engine.py). We checked the recorded feedback in those requests. All 33 requests were live. They came from eight searches in two matched groups, 22 requests in kit repetition 3 and 11 in ToolHang repetition 5. Four requests in unrestricted kit search contained a difference in the type of failure. Even when a failure stays the same, a change in the step count can change the prompt. This calculation holds the original choice of parent fixed.

<details>
<summary>Count affected search slots, jobs, later requests and their jobs</summary>

```bash
uv run --locked python - <<'PY'
import csv, json
from pathlib import Path
root = Path("report/results")
data = json.loads((root / "replica/summary.json").read_text())
with (root / "registered/proposals.csv").open() as source:
    proposals = list(csv.DictReader(source))
for outcome_only in (False, True):
    parents = set()
    for row in data["mismatches"]:
        if not row["record"].startswith("search/"):
            continue
        if outcome_only and row["original_outcome"] == row["replay_outcome"]:
            continue
        _, task, seed, method, _, slot, _ = row["record"].split("/")
        parents.add((f"{task}/{seed}/{method}", int(slot)))
    uses = [p for p in proposals if (p["job"], int(p["anchor"] or 0)) in parents]
    print(len(parents), len({j for j, _ in parents}), len(uses), len({p["job"] for p in uses}))
PY
```

The first line includes every mismatch and gives `46 25 33 8`. The second keeps only changes to the outcome category and gives `5 4 4 1`.

</details>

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

## Which measurements do the generated programs use?

The [development plan](refit/README.md) specifies the byte-level intervention and the parent comparisons. The [case rule](refit/CASES.md) fixes the examples. The quick audit reconstitutes contrasts from the trial rows, checks the program masks, recomputes the example selection and checks clip hashes, source identity, frame count and duration. The full audit also derives every action prefix and metadata field from the restored journal.

```bash
uv run --locked python -m report.refit_view --verify
uv run --locked python -m report.bundle restore report/refit/evidence runs/peg-refit-v1 --development
uv run --locked python -m report.refit_plan verify
uv run --locked python -m report.refit_eval export --output runs/refit-copy
diff -qr report/refit/results runs/refit-copy
uv run --locked python -m report.refit_cases report/refit/videos --verify
```

For the initial data collection we used `uv run --locked python -m report.refit_eval run`, then exported the tables. The original video command was `uv run --locked python -m report.refit_cases runs/refit-videos`. Repeating the latter to a fresh directory replays commands in the simulator. The packaging command is `uv run --locked python -m report.bundle pack development report/refit/evidence --root runs/peg-refit-v1`. Generate the local page once in a new publication directory with `uv run --locked python -m report.refit_view --root PATH`, where `PATH` contains the plan, results and videos.

## Check the camera estimates without rerunning the robots

The [camera diagnostic](KIT_DIAGNOSIS.md) reads stored RGB-D and joint frames and recomputes fits with both cameras, the base only and the wrist only. Board geometry is used only to score the returned measurements. See the [coordinate correction](KIT_AXES.md) and [collision-box tests](../../../tests/test_target_check.py). After restoring the two supplementary journals, run

```bash
uv run --locked python -m report.target_check routing runs/route-camera-copy
diff -qr report/routing/targets runs/route-camera-copy
uv run --locked python -m report.target_check race runs/race-camera-copy
diff -qr report/race/targets runs/race-camera-copy
```

## Does validation miss stronger programs?

The [validation experiment](race/README.md) fixes two screening folds per archive. [An independent check](../../../studies/report/check_race.py) reconstructs all 960 allocation records with separate code, including repeated leaders and final ties. It checks all 1,000 evaluated proposals and 240 checkpoint identities against the original tables. Each fold chooses a single program for all 20 assessment layouts. Maximum is an optimistic diagnostic using the assessment half.

```bash
uv run --locked python -m report.check_race
uv run --locked python -m report.race_order report/race/orders --verify
uv run --locked python -m report.race_view --verify
uv run --locked python -m report.bundle restore report/race/evidence runs/archive-race-v1 --development
uv run --locked python -m report.race_plan verify
uv run --locked python -m report.race_eval export --output runs/race-copy
diff -qr report/race/results runs/race-copy
```

The original collection command is `uv run --locked python -m report.race_eval run`. The archive command is `uv run --locked python -m report.bundle pack development report/race/evidence --root runs/archive-race-v1`. No development run revises a primary score.

The [post hoc order analysis](race/ORDER.md) uses only the released trials and proposal tables. Its [exact calculation](../../../studies/report/race_order.py) counts possible selections with integer weights and checks the published ordering against the recorded choices. Recompute the [240 decision probabilities](race/orders/decisions.csv) and [distribution over 10,000 shared reshuffles](race/orders/summary.json) with `uv run --locked python -m report.race_order runs/order-copy`. The [viewer](race/index.html?run=24&orders=1) also recalculates both before rendering. The exact mean is conditional on the original screening and assessment halves.

## Do the choices transfer to fresh starts?

The [transfer plan](portability/README.md) binds every feasible choice to the published screening record before any further assessment. The [720 decisions](portability/results/decisions.csv) share 143 distinct programs. The [analysis](../../../studies/report/portability_eval.py) retains both choices for every search and follows all 120 searches. The [results](portability/RESULTS.md) distinguish individual successes from the effect of replacing a screening rule. Neither a different layout order nor the retrospective maximum can choose a program here.

The first two checks need the full Git history and public tables. The last three commands also require the restored main journal.

```bash
uv run --locked python -m report.portability_plan verify
uv run --locked python -m report.portability_eval verify --output report/portability/results
uv run --locked python -m report.bundle restore report/portability/evidence runs/selection-transfer-v1 --development
uv run --locked python -m report.portability_eval export --output runs/portability-copy
diff -qr report/portability/results runs/portability-copy
```

The collection command was `uv run --locked python -m report.portability_eval run`. We used `uv run --locked python -m report.bundle pack development report/portability/evidence --root runs/selection-transfer-v1` to archive the journal. Both screening folds and all rules use the same physical execution whenever they chose the same program for a layout. Treating every use of a score as a new independent observation would exaggerate precision.

## Should the agent edit after the three founders?

Check the [60 locked decisions](../../../studies/report/branch/choices.csv) and the [allocation results](branch/RESULTS.md) from a full clone. Both checks use the published tables, without new simulations or queries.

```bash
uv run --locked python -m report.branch_plan verify
uv run --locked python -m report.branch_eval --verify
```

The first command reconstructs the decisions from the public placement counts of the first three slots and verifies the publication history. The second requires that the decisions were committed before the transfer results. It recomputes the transfer scores, matches the two available continuations and counts every way to assign the same number of phase continuations within each task. The [checks on small examples](../../../tests/test_branch_eval.py) compare the counts with exhaustive enumeration. To write a separate copy of the results use `uv run --locked python -m report.branch_eval runs/new-branch`. All positions are reuses of the preceding transfer experiment.

## Check calibration and the proposed feedback

The [calibration check](feedback/RESULTS.md) compares a new wrist observation with a constant adjustment estimated from the same program's **other** measured search starts. [Public feedback](../../../studies/report/entry_feedback.py) accepts only a tick, a constrained observation status and the two estimated offsets. The [scorer](../../../studies/report/feedback_check.py) adds the reference when computing errors. The first verification uses the published samples. The second requires the restored main search journal, inserts the text into copies of the original request bodies and checks the serialized byte counts. Both are offline.

```bash
uv run --locked python -m report.feedback_check --verify
uv run --locked python -m report.feedback_check --verify --journal
```

## Check the illustrative pilot budget

The [design calculation](next/RESULTS.md) uses the published peg development trials. Run `uv run --locked python -m report.next_budget --verify` to recover both paired outcome matrices, the alternative treatment of the single missing trial, all allocation and variance estimates and the [interactive calculator](next/results/index.html). To export them to a new directory use `uv run --locked python -m report.next_budget runs/new-budget`. No model or simulator is needed.

## Does the held-peg estimate help outside the selected programs?

The [archive extension](uptake/README.md) includes all 502 evaluated proposals from B and E on peg insertion. The [complete results](uptake/RESULTS.md) distinguish the number of proposals with a direct call from the number of independent searches with one. To inspect an archive, open the [validation viewer](race/index.html?run=17&measurement=1) and expand the placement comparison beneath the ten slots. It combines both halves. No masked score is used to screen candidates.

The quick check uses the two published tables. After restoring the main and validation experiment journals above, the remaining commands audit all unmodified records, public reset identities, masked sources and the common physical prefix before any change in commands.

```bash
uv run --locked python -m report.uptake_eval verify --output report/uptake/results
uv run --locked python -m report.bundle restore report/uptake/evidence runs/peg-uptake-v1 --development
uv run --locked python -m report.uptake_plan verify
uv run --locked python -m report.uptake_eval export --output runs/uptake-copy
diff -qr report/uptake/results runs/uptake-copy
```

The original collection command is `uv run --locked python -m report.uptake_eval run` and the archive command is `uv run --locked python -m report.bundle pack development report/uptake/evidence --root runs/peg-uptake-v1`. The 4,320 additional assignments hide the held-peg estimate during placement only. The 17,080 original executions used for pairing belong to the validation experiment and must not be added again to the simulator cost.

## Rebuild the ICML-style report

Use the [locked project environment](../../DEVELOPMENT.md#install) and [Tectonic](https://tectonic-typesetting.github.io/) on `PATH`. The publication build uses version 0.17.0, the SHA-256 checked [ICML 2025 archive](https://media.icml.cc/Conferences/ICML2025/Styles/icml2025.zip), and a fixed PDF build epoch. The timestamp is the publication of the last data table in `82dbef5` (16 December 2026 at 12:09:07 UTC). Keep the final document unchanged by choosing a separate output.

```bash
uv run --locked python -m report.paper --output runs/paper-copy.pdf
```

The repository [overview](results/overview.png) shows all 325 searches using the paper's per-search figure. Recreate it after verifying the registered estimates with `uv run --locked python -m report.main_figures runs/overview.png`.

The first PDF build downloads the style and any missing TeX resources. With cached fonts and packages, add `--style path/to/icml2025.zip` for an offline build. The [builder](../../../studies/report/paper.py) reads the published tables, verifies their inputs, creates the figures in a temporary directory, runs Tectonic and checks its log for missing references, glyphs and overflow. The paper needs the released evidence tables and films, without the restored simulator journals. [Development paper build instructions](README.md) refer to the earlier development-only draft.
