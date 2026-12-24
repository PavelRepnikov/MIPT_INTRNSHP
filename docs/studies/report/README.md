# Which Robot Programs Transfer?

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

[Final ICML-style paper](final.pdf) · [Browse 325 searches](results/index.html) · [Peg measurement comparison](refit/index.html) · [Validation decisions](race/index.html) · [Reproduce the results](REPRODUCTION.md)

The [main study](results/README.md) tested whether estimated clearance can tell a coding agent when to change its grasp. The geometry and phase-only methods each averaged 2.45% on unseen ManiSkill layouts. They differed by a geometry-directed edit in one search. Four selected placement changes supplied almost all phase-only peg wins. Fresh sampling performed better on kits and no program completed ToolHang.

## How to read the release

| Question | Where to look |
|---|---|
| Which results were fixed in advance? | [Protocol](../../PROTOCOL.md), [preregistration](../../../studies/study/registration.json), [selection before testing](../../../studies/study/selection.json) and [amendment log](../study/DEVIATIONS.md) |
| What did the model generate? | [Matched search explorer](results/index.html), [proposal table](results/registered/proposals.csv) and [sealed response archive](../../../studies/report/results/evidence/search.json) |
| How well did it generalize? | [All registered effects](results/registered/summary.json), [validation curves](results/registered/curves.svg), [held-out assignments](results/registered/panels.csv) and [video index](../../../studies/report/results/videos/index.json) |
| Did the search reach the proposed mechanism? | [Opportunity counts](../../../studies/report/results/bottlenecks/summary.json), [edit decisions](../../../studies/report/results/diagnostics/decisions.csv) and [physical changes](../../../studies/report/results/mechanics/summary.json) |
| How accurately can the robot measure the held peg? | [Pre-placement results](PEG_RESULTS.md), [estimate errors](../../../studies/report/results/peg-signal/summary.json) and [observations by source](../../../studies/report/results/peg-signal/parents.csv) |
| Would a fixed offset suffice? | [Calibration across starts and a feedback prototype](feedback/RESULTS.md) |
| What did the retries accomplish? | [Retry audit](REPAIRS.md), [proposal histories](../../../studies/report/results/repairs/attempts.csv) and [totals by attempt](../../../studies/report/results/repairs/summary.csv) |
| Could interruptions or replays change the interpretation? | [Sensitivity](../../../studies/report/results/interruptions/contrasts.csv), [recurrence](../../../studies/report/results/overlap/summary.json), [serial checks](../../../studies/report/results/serial/summary.csv) and [all recorded inputs](../../../studies/report/results/replica/summary.json) |
| Is the bottleneck discovery or selection? | [Leader tie break](ranking/README.md), [screening the archive](race/index.html) and [the effect on new starts](portability/RESULTS.md) |
| Do discarded programs use the held-peg measurement? | [Measurement comparison across 502 proposals](uptake/RESULTS.md) and [slot-level comparison](race/index.html?run=17&measurement=1) |
| Which observations matter? | [Paired peg videos](refit/index.html), [kit failure warnings](FRAMES.md), [unseen faults](../../../studies/report/results/frame-transfer/summary.csv), [backup selection](routing/RESULTS.md), [frame retention](TOOL_RESULTS.md) and [frame recognition](cues/index.html) |
| Which searches deserve seven more edits? | [Decisions from the first three programs](branch/RESULTS.md) and [the rule chosen in advance](branch/README.md) |
| How many searches and how many starts? | [Allocation comparison](next/RESULTS.md) and [interactive calculator](next/results/index.html) |
| What should change next? | [Priorities, tests and a proposal for a fresh comparison](IMPROVEMENTS.md) |

## How much work did the follow-ups require?

These comparisons reuse programs generated in the main study. They made **zero additional model requests**. The [main budget](results/README.md) is separate. A failed attempt uses its assignment. Recorded command counts exclude interruptions with no saved trajectory.

| Development experiment | Assigned | Recorded | Lost | Recorded commands | Active hours |
|---|---:|---:|---:|---:|---:|
| [Leader tie break](../../../studies/report/ranking/results/summary.json) | 1,220 | 1,217 | 3 | 192,080 | 0.24 |
| [Kit backups](../../../studies/report/routing/results/summary.json) | 2,400 | 2,400 | 0 | 423,088 | 0.44 |
| [Selected peg programs](refit/results/summary.json) | 8,316 | 8,315 | 1 | 820,043 | 0.87 |
| [Wider validation](race/results/summary.json) | 34,200 | 34,200 | 0 | 4,863,268 | 4.27 |
| [All peg proposals](../../../studies/report/uptake/results/summary.json) | 4,320 | 4,320 | 0 | 428,396 | 0.39 |
| [ToolHang recognition](../../../studies/report/cues/results/summary.json) | 1,780 | 1,780 | 0 | 1,780,000 | 0.93 |
| [Selected programs on new starts](../../../studies/report/portability/results/summary.json) | 28,600 | 28,600 | 0 | 4,383,725 | 4.16 |
| **Total** | 80,836 | 80,832 | 4 | 12,890,600 | 11.30 |

Wider validation supplied the original peg executions for the comparison across all proposals. The 4,320 extra assignments tested masked versions of the same programs. A repeated choice in multiple comparisons costs one physical execution for that program and layout. The [full replay](REPRODUCTION.md#check-every-distinct-recorded-input) took a further 4.82 active hours. The table excludes verification, film rendering and analysis. The [release check](../../../studies/report/release.py) reconstructs the totals from the sealed journals' summaries.

Use the [verification guide](REPRODUCTION.md) for the final paper and evidence. The following sections preserve the earlier development-only study and its reconstruction commands.

## Development report

[Read the development paper](development.pdf) · [Watch the autonomous insertions](../experiments/results/discovery/insertions/index.html) · [Inspect paired edits](../experiments/results/discovery/paired/index.html) · [Videos and tables](../../../studies/experiments/results/)

This earlier draft covers development work for the [MIPT assignment](../../references/assignment.pdf). It separates [autonomous DeepSeek search](../experiments/MECHANISM.md) from [controlled changes to one generated controller](../experiments/HOUSING.md), [numerical evolution](../experiments/NUMERIC.md), [single edits](../experiments/EDITS.md) and a [second look at the opening](../experiments/REOBSERVATION.md). All experiments used development layouts. Appendix H presents the [registered exploratory comparison](../../PROTOCOL.md#step-9-preregistration) of whole searches and the [power analysis](../study/POWER.md). It contains no main-study observations.

## Verify the numbers without simulation

```bash
uv run --locked python -m report.verify
```

The [verification script](../../../studies/report/verify.py) ranks the published search trajectories, reconstructs the distinct-behavior archive, redraws each parent and checks the editable phase against per-layout evidence. It regenerates each numerical proposal from the published settings and random streams. It checks the source hashes, checkpoint winners, charged budgets, action counts and IK counts. It requires identical action hashes and outcomes for repeats of a program on the same layout. It recomputes the validation curves, mean differences and paired bootstrap intervals from the CSVs.

The same command checks the [interrupted second measurement](../experiments/REOBSERVATION.md#results) and re-estimates the opening in the [17 public camera frames](../../../studies/experiments/results/peg-occlusions.npz) with missing initial targets. It compares all 112 control histories across the two measurement studies and checks for unexpected changes outside the inferred targets. To print individual center estimates in millimeters, run `uv run --locked python -m report.occlusions`.

These checks establish consistency of the published records. Recomputing diagnoses for entire trajectories requires the original observation sequences. The full [journal audit and physics replay](../experiments/README.md#use-the-research-record) cover different levels of evidence.

## Autonomous discovery journals

The [discovery archives](../../../studies/experiments/results/discovery/) contain original requests, recorded replies, source, reset frames, episode journals and checksums from development runs. Candidate code is untrusted. Keep it inside the isolated evaluator. A journal contains evaluator diagnostics for auditing. Neither those private records nor the API key are available to generated policies.

Run this from the repository root for a **single offline check of the published autonomous studies**. No key or simulator is needed.

```bash
uv run --locked python -m report.autonomous
```

The [verification script](../../../studies/report/autonomous.py) checks the released configurations, journals and outcomes. It rebuilds each model request from the history available then, applies the response to a temporary copy of the original parent, checks the edit and matches the stored source or reason for rejection. It compares all [search rows](../../../studies/experiments/results/discovery/searches.csv), [progress curves](../../../studies/experiments/results/discovery/curves.csv), the [cost ledger](../../../studies/experiments/results/discovery/costs.csv) and the [interactive dashboard](../experiments/results/discovery/searches.html) against the journals. Keep model-generated actions separate from post-study measurements.

With the full local Git history, add `--history`. The [provenance check](../../../studies/report/provenance.py) recomputes the original source, dependency and scene split hashes directly from each recorded commit. It also checks the study plans against their starting versions, the prediction file against the parent of the first paired publication and the paired journal against that publication. It never imports an earlier implementation. These checks can establish consistency with a versioned design and saved replies. They cannot establish server-side randomness or the time at which a model actually received a request.

For Step 8 the audit also checks the rotation of the three founder instructions, matches their request hashes to the fifth pilot and counts identical response texts and program syntax trees. It checks all new founders against every accepted program in Step 7. A match would stay in the reported sample. Audit output gives both the number of usable replies and distinct programs.

The audit separately reconstructs the [transfer schedule](../experiments/TRANSFER_PLAN.md) and its 4,264 original executions. It checks the movement table, the viewer and the replay records against those executions. These offline checks compare recorded traces. The [live study replay](#checking-every-saved-execution) and [transfer replay](#transfer-to-the-other-development-layouts) run the programs again inside the simulator.

The `search_progress` counts in the output compare each fresh mutation with its direct parent on the same search scenes. A repeated action sequence with the same outcomes on every scene has the same behavior hash. The `cohort_founders.by_instruction` counts group initial programs by the actual instruction, then follow parent links to attribute later requests to their first ancestor. Later requests include retries. Counts of lifts and entries here refer only to the initial programs. Both analyses were chosen after seeing search outcomes.

The [offline checker](../../../studies/report/evidence.py) validates a fresh extraction against the manager's evidence digest and recomputes scores, selection, decisions, timing and costs. Verification does not call DeepSeek or start a simulator. It cannot confirm that a physics trace is genuine. For an independent check, repeat the recorded study on the pinned simulator. The second command leaves the verified files in a new directory.

```bash
uv run --locked python -m report.evidence verify experiments/results/discovery/assembly-probe.tar.xz
uv run --locked python -m report.evidence verify experiments/results/discovery/assembly-probe.tar.xz --extract runs/check-assembly
uv run --locked python -m experiments report runs/check-assembly
```

To repeat the [D2 search](../../benchmarks/ASSEMBLY.md#autonomous-integration-trial) from saved replies, use the extracted `replay.json`. This runs the simulator without provider access. The manager checks the recorded requests and outcomes, including the selected checkpoint, hashes of actions and reset matching. Choose new output paths for subsequent runs.

```bash
uv run --locked python -m experiments run runs/check-assembly/replay.json --output runs/replay-assembly
uv run --locked python -m experiments verify runs/replay-assembly --audit
```

To audit all published autonomous runs and rebuild a cost ledger and interactive search dashboard locally, run

```bash
mkdir -p runs/checked
uv run --locked python -m report.evidence index experiments/results/discovery/*.tar.xz --costs runs/checked/costs.csv --html runs/checked/searches.html
```

The ledger includes any paired edits. The dashboard compares searches only. Each archive counts once and excludes replay, testing and rendering. Input and output token totals refer to actual responses. A lost reply would be recorded under `unknown_usage`. The observer time covers diagnostics during search. Wall time counts active sessions, and a partial time flag marks a lower bound.

[Per-search analysis](../../../studies/report/discovery.py) reads the phase-only archives. It counts retries, fresh decisions, eligible selections and distinct first parents separately. For peg insertion it additionally estimates the two equivalent vertical wrist turns at reset using RGB-D and forward kinematics. Jaw-angle errors are available on a subset of failures. The output preserves their denominator.

The [cost ledger](../../../studies/experiments/results/discovery/costs.csv) distinguishes assignments from attempts and completed episodes. A rejected proposal uses its assigned budget. A simulator attempt can stop before it writes a result, and a completed episode from an incomplete batch can earn zero credit. A proposal cell in the [dashboard](../experiments/results/discovery/searches.html) counts credited placement arrivals. The search-level diagnostics in `searches.csv` include all saved trials. The `unscored_trials` column gives the number from interrupted batches.

The [phase-only episode table](../../../studies/experiments/results/discovery/episodes.csv) gives every assignment in search, validation and research scoring. Match a row by study, task, search seed, panel, checkpoint if applicable, proposal number and scene. `driver_place_steps` counts commands attributed to placement. `observer_place` indicates that the public observer detected arrival for the object in the diagnosis. Validation and research omit the observer. The private milestone columns give the first action at which the evaluator recorded the event. An empty field can indicate an absent event, unavailable measurement or unexecuted trial. Check the task, status and execution columns first. Only the `success` column gives native credit.

Compare program hashes in `policy` when checking what the manager used on each panel. Use `exception` and `error_line` for the worker failure type and source line where available. Heights in `lowest_tool_mm` come from forward kinematics. Nearest tool offsets use the axes and center of the sensor estimate at pickup. The [observer](../../../src/search/repair/tracking.py) reports them during approach failures and adds jaw angle for the peg. Where the peg observer attempted an entry check, `entry_tick` records its time. A stable hold by itself is insufficient to vote. The `clearance` field gives the outcome of that check.

The [retry table](../../../studies/experiments/results/discovery/repairs.csv) is an exploratory check prompted by repeated errors in search 1107. A row is a maximal run of consecutive `repair` requests. The origin is the slot immediately before the first retry. A repeated error requires two consecutive proposals that failed on every layout, with matching outcome, exception type and number of executed actions on each corresponding layout. Line numbers may change. These matches identify similar observed failures, without proving identical causes. Zero-action repeats are a subset. A final `evaluated` status means the repair produced at least one ordinary execution, which can still fail the task.

For example, rebuild one pilot with the optional forecast using

```bash
mkdir -p runs/checked
uv run --locked python -m report.discovery experiments/results/discovery/peg-symmetry.tar.xz \
  --csv runs/checked/searches.csv --curves runs/checked/curves.csv \
  --episodes runs/checked/episodes.csv --repairs runs/checked/retries.csv --project 24
```

### Interrupted search evidence

During [the fifth peg pilot](../experiments/FEASIBILITY.md#fifth-pilot-plan), the simulator stopped during proposal 8 of search 746. The reply was already on disk. The manager retained the first five episode journals and a marker for the next layout. The [archive checker](../../../studies/report/evidence.py) checks this prefix, the next seed, zero credit and the remaining reservations. The interrupted study has `replayable=false`, no full transcript and a lower bound on active time. The ordinary `experiments verify --audit` and `experiments parents` commands still require complete evidence. The read-only analysis accepts a documented interruption for feasibility estimates.

Run the [individual proposal check](../../../studies/report/recheck.py) on the same simulator to compare the original five traces and repeat the three additional executions in the [verification record](../../../studies/experiments/results/discovery/peg-symmetry-recheck.json). The check uses the archived program and its reset frames. It compares actions, state hashes, outcome, feedback and solver counts, excluding elapsed time and the machine-specific raw capture hash. It cannot retroactively give a program search credit. No API calls are made.

```bash
uv run --locked python -m report.recheck experiments/results/discovery/peg-symmetry.tar.xz \
  --job PegInsertionSide-v1/746/phase --slot 8 \
  --reference experiments/results/discovery/peg-symmetry-recheck.json
```

Use `--scene 0 --video runs/check.mp4` in place of `--reference …` to record a trace from a single previously saved scene. Use a new destination. The replay stays in the isolated worker and never imports the proposed code in the reporting process.

### Checking every saved execution

The [search replay tool](../../../studies/report/replay_searches.py) checks all **completed** search, validation and research episodes in a search archive, including failed programs and recorded trials from a partial batch. It first rebuilds requests and programs offline. Then it executes the programs inside the worker on the saved public reset frames. The original and repeated traces must match in every action, state hash, outcome, milestone, driver tag, diagnosis and solver count. The fingerprint excludes elapsed time and the raw capture before the [reset rounding check](../../../src/search/resets.py). It retains the hash of the observation the program actually received.

For a small check on the GPU, run

```bash
uv run --locked python -m report.replay_searches \
  experiments/results/discovery/assembly-probe.tar.xz \
  --work runs/verify-assembly --output runs/assembly-replay.json
```

Pass one or more original search archives. For paired edits use the separate [matched replay](../../../studies/report/mechanism.py). The optional `--work` path preserves completed checks per search and ties them to the code, original evidence and trajectory hashes. Reuse it to resume after a stop. A fresh directory reexecutes all trials. Use the optional `--reference` instead of `--output` to require agreement with an earlier receipt. Verification consumes simulator time and makes no requests to the model.

The [full replay receipt](../../../studies/experiments/results/discovery/search-replays.json) covers all eight original search journals. It records counts and a digest over the checks for each search. The offline `report.autonomous` check recomputes these digests from the original journals. To repeat the physical executions on the GPU, run

```bash
data=experiments/results/discovery
uv run --locked python -m report.replay_searches \
  "$data/assembly-probe.tar.xz" "$data/peg-entry.tar.xz" "$data/peg-patch.tar.xz" \
  "$data/peg-frames.tar.xz" "$data/peg-arrivals.tar.xz" "$data/peg-symmetry.tar.xz" \
  "$data/object-discovery.tar.xz" "$data/peg-mechanism.tar.xz" \
  --work runs/verified-live --reference "$data/search-replays.json"
```


**Full reexecution.** In a separate checkout with no provider credentials, the 64 searches in the [replay receipt](../../../studies/experiments/results/discovery/search-replays.json) reproduced 4,879 recorded episodes, 629,340 commands and 634,219 physical state hashes. The 18 successful executions include repeated wins. The [paired replay](#matched-peg-edits) added 648 episodes, 64,678 commands and 65,326 state hashes. Together these checks cover every one of the original **5,527 stored episodes**, including failures, and match **694,018 commands and 699,545 state hashes**. They do not reconstruct an unrecorded attempt. Neither the transfer panel nor the unscored recheck of the interrupted proposal enters these totals.

Several verification processes stopped before the end. The reexecution tool checked each completed checkpoint against its source and reran any unfinished search. The 8,173.2 seconds in the search receipts sum completed search checks only. They exclude incomplete checks, offline reconstruction and the separate paired replay. Verification shared the machine with other jobs and incurred no provider charges.

### Successful peg programs

Open the [insertion viewer](../experiments/results/discovery/insertions/index.html) from a checkout. Keep the adjacent MP4 and `.py.txt` files beside it. The menu lists every successful proposal and scene in the Step 8 collection. A repeated validation appearance of the same trajectory uses one clip and preserves both checkpoint labels. For successful search mutations a second video shows the actual parent on that layout. `First change` jumps to the first different command. The timeline includes reset, then one frame per action at 20 Hz. Both programs keep their own stopping times.

The [index](../../../studies/experiments/results/discovery/insertions/index.json) records the panel, policy and state digests, native events and file checksums. The [trace](../experiments/results/discovery/insertions/trajectory.csv) gives millimeter coordinates of the peg head in the hole frame and its Euclidean distance to success after each command, measured by the evaluator in replay. Selection and prompts never used those coordinates. Source links are inert copies of archived proposals. The generator and evaluation environment are the same ones used for unsuccessful proposals.

To reproduce the first success by running its saved source in the isolated worker, use

```bash
data=experiments/results/discovery
uv run --locked python -m report.recheck "$data/peg-mechanism.tar.xz" \
  --job PegInsertionSide-v1/1112/phase --slot 6 --scene 43 --video runs/first-insertion.mp4
```

To regenerate the position trace in the simulator, run

```bash
data=experiments/results/discovery
uv run --locked python -m report.insertions "$data/peg-mechanism.tar.xz" \
  --reference "$data/insertions"
```

The second command replays archived actions, checking every state hash, reset and termination. Pass `--output runs/insertions` in place of `--reference` to render new videos and export the source, measurements and comparison page. The full-program replay above separately checks that the original programs reproduce the actions. A visual replay adds no new evidence about performance on other layouts.


### Matched peg edits

[Study results](../experiments/MECHANISM.md) · [Predictions made before editing](../../../studies/experiments/results/discovery/peg-paired-predictions.json) · [Interactive comparison](../experiments/results/discovery/paired/index.html)

Download the HTML file and open it locally. Select a search seed, then select an original or edited program on a specific layout. The page opens on the first search with a native success. Compare gains, retained successes and losses on each layout. Switch the table to minimum distance, change from the original, task stage or contacts. Expand the case to read the generated program or a diff of the edit, and to get the exact video command. Candidate source is for inspection only.

For a separate copy of the results, run this from the repository root in Bash. Choose new output names. The [verifier](../../../studies/report/mechanism.py) reconstructs the first qualifying parent in each of 24 searches, the votes, prompts, randomized edit order, source hashes and every trial assignment. It rejects a prediction that differs from the original receipt. No model or simulator is needed.

```bash
mkdir -p runs
data=experiments/results/discovery
study=("$data/peg-mechanism.tar.xz" "$data/peg-paired.tar.xz" \
       experiments/designs/paired-mechanism.json "$data/peg-paired-predictions.json")
uv run --locked python -m report.mechanism verify "${study[@]}" \
  --output runs/paired-tables --programs runs/paired-sources \
  --diagnostics "$data/paired/approach.json" --view runs/paired-tables.html
```

- [Parents](../../../studies/experiments/results/discovery/paired/parents.csv) includes searches with no eligible decision. The unchanged parent is the source of every edit in that search. Use the job key and candidate index to join [trials](../../../studies/experiments/results/discovery/paired/trials.csv) to `programs.csv` from the command above. Index zero is the parent. Indices 1–4 follow the recorded random order within each parent. Grasp 1 in the viewer means the first grasp edit for that parent.
- The [request table](../../../studies/experiments/results/discovery/paired/requests.csv) keeps one row per model call in generation order. Matched siblings share a job and prompt digest for each permission. `reply_sha256` hashes the returned source text. `repeat_of` points to the earliest identical reply. A function with the same syntax tree as its parent is rejected as `unchanged` even when its comments differ. Each child has eight assignments, so count its tokens only once.
- [Native estimates](../../../studies/experiments/results/discovery/paired/summary.json) include every assigned trial. The [independent calculation from CSV](../../../tests/test_discovery_report.py) verifies group assignment, recoveries, losses, the interaction and its parent bootstrap. An unexecuted child is a zero for native success. A zero in `identical_actions` means that the recorded commands changed, with the first differing action numbered from one. A blank comparison means the row has no complete parent–child pair.
- The [distance and contact record](../../../studies/experiments/results/discovery/paired/approach.json) comes from an isolated rerun after scoring. It stays outside the parent prompts and evaluation. Measurements in the interactive table apply to a single complete trajectory. Changes and aggregate physical comparisons require both original and child to have finished without a policy error. A hatched cell or missing value gives no physical evidence.
- [Programs and changes](../../../studies/report/mechanism.py) are extracted as plain text and unified diffs. The viewer shows the verified changes inline as text with only the fixed viewer script enabled. The original replies for invalid and duplicate edits remain in `inputs.json` in the paired journal.

To verify every executed original and child in the simulator, use the same `study` array from the previous block in the same shell. The [measurement code](../../../studies/report/approach.py) must reproduce all saved action and state hashes, native outcomes, closest approaches, and contacts. To measure a separate fresh copy, use `--measure runs/approach.json` in place of `--reference` and its path. No API key is needed.

```bash
uv run --locked python -m report.mechanism replay "${study[@]}" \
  --reference "$data/paired/approach.json"
```

### Grip position at first lift

The [post hoc grip audit](../experiments/GRIP_AUDIT.md) uses the **same 648 executions** as the paired comparison. The [evidence table](../../../studies/experiments/results/discovery/grips/evidence.csv) reports what each parent prompt showed about the eight search layouts. The [trial table](../../../studies/experiments/results/discovery/grips/trials.csv) instead covers the paired layouts. The [program summaries](../../../studies/experiments/results/discovery/grips/programs.csv) describe a program across its assigned scenes. A blank grip means there is no recorded lift. An unexecuted edit still has all its assigned rows. A lift before a later error is measurable. Gap and contact comparisons require a complete pair.

Use the `study` and `data` variables from the preceding example. To regenerate the [viewer](../experiments/results/discovery/paired/index.html) with the additional position measurements, run

```bash
uv run --locked python -m report.mechanism verify "${study[@]}" \
  --diagnostics "$data/paired/approach.json" --lift-data "$data/grips" \
  --view runs/paired-with-lifts.html
```

For the full physics check, use one command in place of the earlier `replay` command. It verifies all original results and the additional [lift coordinates](../../../studies/experiments/results/discovery/grips/positions.json). Use `--grips runs/fresh-lifts` instead of `--check-grips` and its path to write a new export.

```bash
uv run --locked python -m report.mechanism replay "${study[@]}" \
  --reference "$data/paired/approach.json" --check-grips "$data/grips"
```

The [measurement code](../../../studies/report/grips.py) projects the tool center onto the axis from the peg center to the orange tip and independently transforms it into the peg frame. It checks these positions and the half length to within one micrometer before recording millimeter values. The stored precision makes tiny numerical changes visible during replay. It does not describe the accuracy of real sensors. An offline audit can check coverage, the first lift step, action and state prefixes, and consistency of the derived values. Repeating the simulation is necessary to verify the coordinates themselves.


## Checking first placements in Three Piece Assembly D2

The [interactive replay](../experiments/results/discovery/assembly.html) uses the four neighboring recordings. Select a layout and step through the first passing check. To regenerate this file, run `uv run --locked python -m report.assembly_view runs/assembly.html`. Place it next to the four videos to enable playback. The offline `report.autonomous` check compares the embedded data and movie fingerprints with the released files.

The [D2 audit](../../../studies/report/assembly.py) selects every episode whose first placement passed the original predicate in the [three-task archive](../../../studies/experiments/results/discovery/object-discovery.tar.xz). The evaluator replays the commands, checks the robot and object states at every step and reconstructs the eight corners of the insert foot in the ring frame. The [time series](../experiments/results/discovery/assembly-fit.csv) includes both the original check and continuous measurements relative to the ring. It never changes the benchmark score.

```bash
data=experiments/results/discovery
uv run --locked python -m report.assembly "$data/object-discovery.tar.xz" \
  --reference "$data/assembly-fit.csv"
```

Use `--videos runs/assembly-replays` to render all four recordings in a new directory. Use `--output runs/assembly-fit.csv` in place of `--reference` and its path for a fresh table. Offline verification checks case coverage, first-event and loss times, and the identity of each state. Only physics replay can check the measurements against those states.


## Transfer to the other development layouts

The [104-layout check](../experiments/TRANSFER.md) is a separate development measurement of frozen programs. [Compare layouts, recordings and source](../experiments/results/transfer/index.html#1116-16) from a checkout. The menu switches between the founder or selected program and the final leader. The plus sign marks a newly solved layout, the check mark a retained success. **First change** jumps both recordings to the first different command. When one program finishes earlier, its last frame stays visible.

To verify the [execution journal](../../../studies/experiments/results/transfer/trials.tar.xz) and tables alone without a GPU, run `uv run --locked python -m report.transfer_audit verify`. Append `--history` in a full Git checkout to check that the design predates publication. The [movement comparison](../../../studies/report/transfer_motion.py) adds the first different command, exact action and state agreement through lift, entry times and the availability of an opening estimate on the public reset frame. These measurements were added after seeing the results. Reconstruct them with

```bash
mkdir -p runs
uv run --locked python -m report.transfer_motion runs/transfer-motion.csv
cmp experiments/results/transfer/motion.csv runs/transfer-motion.csv
uv run --locked python -m report.transfer_view runs/transfer.html
cmp experiments/results/transfer/index.html runs/transfer.html
```

**Independent replay.** All 41 programs ran again in an isolated worker from a clean checkout without credentials. The [verification record](../../../studies/experiments/results/transfer/checks.json) covers all 4,264 executions, including every timeout. Each one matched its commands, physical states, public reset input and outcome. This adds 424,569 matched commands and 428,833 state hashes. The combined checks for the [original studies](#checking-every-saved-execution) and this panel cover **9,791 recorded executions, 1,118,587 commands and 1,128,378 state hashes**. Replays and repeated uses of one program in the table add no independent observations.

To run the programs against the published journal and compare to the verification record, use a fresh work directory. The second command renders the six prespecified videos from saved actions. It can also run on its own.

```bash
mkdir -p runs
uv run --locked python -m report.transfer_replay \
  --reference experiments/results/transfer/checks.json --work runs/transfer-replays-verify
uv run --locked python -m report.transfer_replay --videos runs/transfer-replays-clips
```

The [supplementary plan](../experiments/TRANSFER_PLAN.md) specifies how we selected programs from the Step 8 journal. The [frozen list](../../../studies/experiments/designs/transfer.json) includes the 24 original searches, even those where all three snapshots correspond to the same program. All source comes from the original proposals. Program verification, measurement and replay require no provider token.

Follow [the schedule instructions](../experiments/TRANSFER_PLAN.md#reproduce-the-schedule) to reconstruct the schedule or start the development panel with the simulator. The following commands take the resulting journal as input. They verify the original assignments, reset frames, program hashes, measurements and costs, write a portable copy into a new directory and then execute all recorded programs again. The last line renders the first gain and loss, when present, for each of the three lineages with an original search win.

```bash
uv run --locked python -m report.transfer_audit publish runs/transfer runs/portable
uv run --locked python -m report.transfer_replay --source runs/portable \
  --output runs/transfer-checks.json --work runs/transfer-replays
uv run --locked python -m report.transfer_replay --source runs/portable \
  --videos runs/transfer-clips
```

The [audit](../../../studies/report/transfer_audit.py) recomputes role scores from episode files, including repeated use of one program and assignments with no saved result. The [analysis](../../../studies/report/transfer_stats.py) treats search seeds and layouts as paired across roles. The [replay](../../../studies/report/transfer_replay.py) skips a program on resume only after verifying its completed checkpoint against its source, code version and the expected trajectories. The resume directory is for checks you run yourself. Use an empty one for independent verification.


## Sensitivity to layout choice

The original intervals resample paired search seeds while holding the eight scoring layouts fixed. We asked two additional questions after observing the results. How much does the mean change when we remove each layout in turn? How much does the spread change when we resample both seeds and layouts? All numbers below are differences in percentage points, first method minus second.

| Study and comparison | All layouts | Range after omitting one layout | Seed-only 95% interval | Joint 2.5th to 97.5th percentiles |
|---|---:|---:|---:|---:|
| Initial, clearance minus phase only | +33.75 | +31.43 to +38.57 | +27.50 to +40.00 | +18.75 to +46.25 |
| Initial, clearance minus random | −12.50 | −14.29 to −10.00 | −23.75 to +1.25 | −31.25 to +3.75 |
| Follow-up, adaptive minus random | 0.00 | −1.79 to +1.79 | −3.91 to +3.13 | −7.81 to +6.25 |
| Follow-up, adaptive minus clearance | −3.91 | −4.46 to 0.00 | −7.03 to −0.78 | −14.06 to 0.00 |

Omitting any single layout preserves both rankings in the initial comparison. The adaptive tie with random conceals opposite effects on layouts 16 and 18. Removing layout 16 shifts the adaptive result to +1.79 points against random and exactly zero against clearance. Removing layout 18 changes the adaptive result to −1.79 points against random.

The `sensitivity` section of `python -m report.verify` includes the layout IDs and every leave-one-out value in that order. The [calculation](../../../studies/report/verify.py) averages the two fixed starts in each seed and layout pair. Each of 10,000 replicates draws a list of search seeds and a separate list of layouts with replacement, both of their original lengths. Every method and start sees the same draws. The calculation uses NumPy's default generator with seed 20261214, restarting for each study. This post-hoc check quantifies sensitivity within a small set of observed layouts and controllers. It leaves the original comparisons and selection decisions unchanged.

## Replay distinct trajectories

The [replay tool](../../../studies/report/replay.py) rebuilds the numerical controllers and evaluates them in the [isolated simulator](../../DEVELOPMENT.md#install). The first command checks the published tables and prints the required episode count without loading the simulator. The next two run a short check and then finish the remaining episodes.

```bash
export OPENBLAS_NUM_THREADS=1
uv run --locked python -m report.replay
uv run --locked python -m report.replay --output runs/numeric-check --stop-after 4
uv run --locked python -m report.replay --output runs/numeric-check --resume
```

Each distinct pair of controller and scene runs once. During the original searches and scoring, every allocation ran separately. We collapsed repeats for this verification only after checking that the recorded trajectories agreed. Across both numerical comparisons **5,304 assignments reduce to 896 distinct pairs**, covering 71 programs and 87,047 actions. The [interrupted forward run](../experiments/EXPLORATION.md#technical-interruption-before-any-scoring) is checked separately.

On a clean checkout of `733b2ab`, we stopped after four episodes, resumed to completion and checked the completed journal again. All **896 trajectories matched**, including 87,047 commands and 87,943 physical state hashes. The measured replay used 1,046.80 active seconds. The complete journal check started no further simulation. This extra verification is separate from the study cost below.

The [reference digests](../../../studies/experiments/results/peg-trajectories.json) cover every command and physical state hash, reset observations delivered to the controller, native outcomes, phase traces, diagnoses and IK counts. They exclude timing and the raw capture fields used to check sparse RGB rounding. A different GPU or simulator stack can change a digest. A mismatch stops the check and leaves the episode in the output directory. Resuming verifies completed episodes before starting the simulator.

With the original local journals, `uv run --locked python -m report.replay --journals runs/experiments` checks every assignment against the corresponding reference. A fresh checkout needs only the committed files for the three commands above. Verification runs are extra computation and contribute no additional samples to the estimates.

## Rebuild the PDF

Use the [project environment](../../DEVELOPMENT.md#install) and put [Tectonic](https://tectonic-typesetting.github.io/) on PATH. The recorded build used Tectonic 0.17.0. From the repository root run

```bash
uv run --locked python -m report.build
```

The build downloads the [ICML 2025 style archive](https://media.icml.cc/Conferences/ICML2025/Styles/icml2025.zip), checks its SHA-256 digest and unpacks four style files in a temporary directory. Tectonic fetches and caches its own TeX packages and fonts on first use. Supply the same archive with `--style path/to/icml2025.zip` to reuse a local copy. With those dependencies cached, the build runs offline. Use `--output runs/paper.pdf` for a separate PDF. The paper uses the template for formatting only.

The [article](study.tex) contains the text and interpretations. The [builder](../../../studies/report/build.py) checks the per-seed research counts against the [initial](../../../studies/experiments/results/peg-paired.json) and [adaptive](../../../studies/experiments/results/peg-adaptive-paired.json) paired comparisons and writes the numerical tables. It extracts the final frames from three grip videos and two opening videos. The [figure code](../../../studies/report/figures.py) reads checkpoint records, the frozen single-edit design and results, the per-seed adaptive differences and the public camera measurements on layout 20. These steps require no simulator, GPU or model key.

Figure 15 in Appendix H uses the [power simulation table](../../../studies/study/planning/power.csv) and [plotting code](../../../studies/study/plots.py). To reproduce the planning inputs, assumptions, estimates and figure independently before building the paper, run `uv run --locked python -m study.power`. The [registered workflow](../study/README.md) keeps future comparison tables, curves and paired differences separate from this development report.

[The autonomous tables](../../../studies/report/live.py) use the separate [discovery ledger](../../../studies/experiments/results/discovery/costs.csv), search records and paired measurements. The published D2 camera sequence comes from the [video](../experiments/results/discovery/assembly-801-5-23.mp4) indexed by [private milestone times](../../../studies/experiments/results/discovery/episodes.csv). The paired figure counts closer, unchanged and farther approaches on the same scenes. It also shows incomplete pairs. Build the report from the saved evidence, then use `python -m report.autonomous --history` to check provenance independently.

## Reconstruct the earlier controlled costs

The [cost table](../../../studies/experiments/results/peg-costs.json) records the original machine's timings. The figure and table inputs in Git suffice to render the paper. To extract costs from a fresh reproduction, complete all seven local [manager experiments](../experiments/README.md) using the same output names. These are the three initial grids and four numerical runs. Also run the [four-program comparison](../experiments/HOUSING.md), [single edits](../experiments/EDITS.md), [second measurement](../experiments/REOBSERVATION.md#reproduce-the-comparison) and [lower-edge estimate](../experiments/SQUARE.md#reproduce-the-comparison). Then run

```bash
uv run --locked python -m report.costs --runs runs > runs/peg-costs.json
```

The planned comparisons use 6,640 slots. Three interruptions each left one charged assignment without an observation. We recorded the [single-edit interruption](../experiments/EDITS.md#interruption-and-treatment-before-continuation), the [adaptive forward interruption](../experiments/EXPLORATION.md#technical-interruption-before-any-scoring) and the [missing opening observation](../experiments/REOBSERVATION.md#interruption-and-treatment). Separate verifications added 272, 1,632 and 224 slots, bringing the total to 8,768. The extra runs contribute no independent samples. An uninterrupted run has just one row per design. Expect wall times to vary. Other diagnostic replays, video capture and software tests are outside the cost table.

On the original machine `uv run --locked python -m report.edits` checks all 271 observations against the verification using the local `runs/peg-edits`, `runs/peg-edits-continuation` and `runs/peg-edits-verification` journals. The checks cover resets, outcomes, all recorded actions and all physical state hashes. The committed summary keeps one digest per program. The [reproduction commands](../experiments/EDITS.md#reproduction) use the frozen plan to regenerate the complete panel directly.

The corresponding checks for the adaptive and opening comparisons are `uv run --locked python -m report.repeat` and `uv run --locked python -m report.opening`. These use the original interruption snapshots in `runs/interrupted`. A clean checkout can reproduce the complete designs directly.
