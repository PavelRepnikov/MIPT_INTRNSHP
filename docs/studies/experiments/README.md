# Research experiment manager

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

Use `python -m experiments` to compare robot program searches on **development scenes**. One JSON file defines the task panels, edit methods, repeated search seeds, checkpoints and spending limits. One output directory preserves the inputs and results. The [study protocol](../../PROTOCOL.md) explains the scientific questions. For the historical experiments see [Steps 1–6](../../RESULTS.md).

## Try a recorded experiment

After [installation](../../DEVELOPMENT.md#install), run from the project root. Planning reads the files and checks budgets without starting a simulator or contacting DeepSeek. Running a recorded design needs the GPU and sandbox. It never needs a key.

```bash
export OPENBLAS_NUM_THREADS=1
uv run --locked python -m experiments plan experiments/configs/stack-replay.json
uv run --locked python -m experiments run experiments/configs/stack-replay.json --stop-after 3
uv run --locked python -m experiments resume runs/experiments/stack-replay
uv run --locked python -m experiments verify runs/experiments/stack-replay
uv run --locked python -m experiments history
```

Open `runs/experiments/stack-replay/report.md`. On the development machine the recorded warm-up selected slot 5. It succeeded on both validation layouts and all four additional research layouts. The normalized validation area was 0.4375. These are small, reused development samples.

![StackCube validation and research scores](figures/stack-replay.svg)

The second example exercises three conditions, shared founders and an invalid edit. The historical [Step 6 pilot](../../src/search/REPAIR.md#matched-deepseek-pilot) sampled replies independently after initialization. This replay preserves those replies. It charged 108 episodes and executed 100. All three methods scored 0/4 on the additional panel. No parent qualified for a placement edit.

```bash
uv run --locked python -m experiments run experiments/configs/peg-replay.json
```

![Peg development comparison](figures/peg-replay.svg)

## Interactive dashboard

The [autonomous discovery dashboard](results/discovery/searches.html) follows the independent coding-agent searches. Choose a study, a task and a seed. In **Autonomous proposals**, select a cell to inspect the proposal's parent, permission, outcome, placement arrivals and grasp votes. Each column represents one proposal, including unsuccessful ones. The last column gives the first eligible parent in each search and the permission the clearance rule would have chosen, when available. [Regenerate the page](../report/README.md#autonomous-discovery-journals) from the published journals without credentials.

[Download the nine-run snapshot](results/development.html) and open it locally, or generate a snapshot of your own runs. The example contains two recorded pilots, three local grids, two [initial numerical runs](NUMERIC.md#paired-results) and two [adaptive runs](EXPLORATION.md#paired-results). The [interrupted forward record](EXPLORATION.md#original-forward-record) is separate. The fixed panels cover [grip and wrist refitting](HOUSING.md), [individual edits](EDITS.md), [a second opening measurement](REOBSERVATION.md) and [partly visible openings](SQUARE.md).

```bash
uv run --locked python -m experiments dashboard
```

Open `runs/experiments/index.html` in a browser. The file works offline. Search the run list, switch tasks or seeds, and use the pointer or arrow keys on the validation chart to inspect checkpoints. **Export CSV** downloads the filtered search rows. The top totals always describe the entire experiment.

The layout table shows which scenes a method solves across search seeds. Switch to **Change from baseline** to see gains and losses on each layout. The last column counts distinct controllers selected across the displayed seeds. Expand a search row for its checkpoints, edit decisions, random draws and numerical parameter changes. Matching program numbers identify identical source within the displayed experiment.

The command verifies completed records and includes saved progress for unfinished runs. Run it again to refresh the snapshot. An optional parent directory selects another collection. Use `--output FILE.html` for a portable copy. The file embeds hypotheses, findings, revisions and report statistics. It excludes prompts, program sources, raw observations, private simulator traces and local paths. Review your own notes before sharing it.

## Design an iteration

Copy a configuration and set a new `id`, hypothesis and motivation. Change one factor at a time when possible. Keep decision thresholds and unsuccessful runs in the research record. Use a fresh directory for each experiment. The default is `runs/experiments/<id>`. Pass `--output PATH` to choose another location.

| Configuration | Tasks × methods × seeds × slots | Search + validation + research | Maximum live calls |
|---|---:|---:|---:|
| [Stack replay](../../../studies/experiments/configs/stack-replay.json) | 1 × 1 × 1 × 8 | 48 + 8 + 4 | 0 |
| [Peg replay](../../../studies/experiments/configs/peg-replay.json) | 1 × 3 × 1 × 3 | 72 + 24 + 12 | 0 |
| [Local grip measurement check](../../../studies/experiments/configs/peg-attachment.json) | 1 × 2 × 1 × 8 | 128 + 24 + 32 | 0 |
| [Local insertion motion check](../../../studies/experiments/configs/peg-insertion.json) | 1 × 2 × 1 × 8 | 128 + 24 + 32 | 0 |
| [Wrist camera clearance](../../../studies/experiments/configs/peg-housing.json) | 1 × 2 × 1 × 8 | 128 + 24 + 32 | 0 |
| [Numerical search, forward grip](../../../studies/experiments/configs/peg-forward.json) | 1 × 3 × 5 × 6 | 720 + 180 + 120 | 0 |
| [Numerical search, short stroke](../../../studies/experiments/configs/peg-short.json) | 1 × 3 × 5 × 6 | 720 + 180 + 120 | 0 |
| [Adaptive rule, forward grip](../../../studies/experiments/configs/peg-adaptive-forward.json) | 1 × 3 × 8 × 6 | 1,152 + 288 + 192 | 0 |
| [Adaptive rule, short stroke](../../../studies/experiments/configs/peg-adaptive-short.json) | 1 × 3 × 8 × 6 | 1,152 + 288 + 192 | 0 |
| [Quick peg pilot](../../../studies/experiments/configs/peg-quick.json) | 1 × 1 × 3 × 10 | 240 + 24 + 12 | 30 |
| [Camera-aware peg pilot](../../../studies/experiments/configs/peg-camera.json) | 1 × 1 × 3 × 10 | 240 + 24 + 12 | 30 |
| [Step 7 sampling plan](FEASIBILITY_PLAN.md) with [pre-placement measurements](../../../studies/experiments/configs/peg-entry.json) | 1 × 1 × 3 × 10 | 240 + 24 + 12 | 30 |
| [Single-function pilot](FEASIBILITY.md#second-pilot-plan) with [fresh founders](../../../studies/experiments/configs/peg-patch.json) | 1 × 1 × 3 × 10 | 240 + 24 + 12 | 30 |
| [Pose timing and frame checks](FEASIBILITY.md#third-pilot-plan) in [the third pilot](../../../studies/experiments/configs/peg-frames.json) | 1 × 1 × 3 × 10 | 240 + 24 + 12 | 30 |
| [Three founders and ranking on arrivals](FEASIBILITY.md#fourth-pilot-plan) in [the fourth pilot](../../../studies/experiments/configs/peg-arrivals.json) | 1 × 1 × 9 × 10 | 720 + 72 + 36 | 90 |
| [Wrist symmetry and dimensions](FEASIBILITY.md#fifth-pilot-plan) in [the fifth pilot](../../../studies/experiments/configs/peg-symmetry.json) | 1 × 1 × 12 × 10 | 960 + 96 + 48 | 120 |
| [Separate checks on kits, ToolHang and D2](OBJECTS.md) with [two new founders](../../../studies/experiments/configs/object-discovery.json) | 3 × 1 × 3 × 6 | 216 + 36 + 18 | 54 |
| [Step 8 parent collection](../../../studies/experiments/configs/peg-mechanism.json) under the [paired plan](MECHANISM_PLAN.md) | 1 × 1 × 24 × 10 | 1,920 + 192 + 96 | 240 |
| [MimicGen assembly probe](../../benchmarks/ASSEMBLY.md#autonomous-integration-trial) | 1 × 1 × 1 × 3 | 6 + 2 + 2 | 3 |
| [Small peg comparison](../../../studies/experiments/configs/peg-small.json) | 1 × 2 × 3 × 20 | 960 + 96 + 24 | 114 |
| [Medium peg comparison](../../../studies/experiments/configs/peg-medium.json) | 1 × 4 × 3 × 30 | 2,880 + 144 + 48 | 342 |
| [Full development matrix](../../../studies/experiments/configs/full-development.json) | 3 × 4 × 5 × 50 | 24,000 + 1,200 + 240 | 2,910 |

The [feasibility pilots](FEASIBILITY.md) used the live phase-only designs. The small, medium and full comparisons are planning templates. A seed determines the founder instructions, parent choices and method order. Fresh provider responses can vary.

**The medium and full templates use an illustrative 50% redirection rate.** Replace it with a measured probability per task before using D as the calibrated ablation. The full development matrix has four validation and four research scenes per task. The [registered study](../../PROTOCOL.md#budget-scenarios) reserves 20 validation and 100 final test scenes, with a calibrated probability for peg and explicitly uncalibrated controls for kits and ToolHang. Inspect a template offline with `uv run --locked python -m experiments plan experiments/configs/full-development.json`.

### Configuration fields

| Field | Meaning |
|---|---|
| `schema`, `id`, `hypothesis`, `motivation` | Use schema 1 and a short identifier made of letters, digits, hyphens and underscores. Describe the prediction and why it matters. These notes stay local. |
| `mode` | `recorded` requires a complete transcript for every job. `live` requires an explicit `--live` on start and resume. `local` runs a [fixed grid](ATTACHMENT.md) or an [adaptive numerical search](NUMERIC.md). |
| `peg_start` | For numerical searches use `forward` or `short`. Requires one founder, both camera options and at most nine proposal slots. Each editable parameter has nine possible values. |
| `tasks` | Map task IDs to three disjoint, nonempty lists of development seeds. Each task gets its own panels. All methods and repetitions share them. |
| `prompt_profile` | Optional task setting for autonomous discovery. [Peg versions](FEASIBILITY.md) require placement entry. [Kits, ToolHang and D2](OBJECTS.md) use `object-frames-v1`. Single-function replies are spliced into the anchor and checked against the complete program. |
| `rank_arrivals` | Optional peg setting with placement entry. On equal native scores rank by the number of trials where the observer reached placement, then progress and earlier slot. Default false. |
| `camera_clearance` | Optional boolean inside the peg task. Include the wrist camera in [development repair geometry](../../src/search/REPAIR.md#camera-housing) and explain its size and sensor timing to every method. Default false. |
| `placement_entry` | Optional boolean inside the peg task. Requires `camera_clearance`. Use [two fits before placement](ENTRY.md) for all clearance votes. Default false. |
| `methods`, `baseline` | List unique method names and choose one of them as the comparison baseline. Use `legacy` alone for the original Step 5 tapes. |
| `seeds` | Distinct unsigned 32-bit search seeds. Each task runs every method for each seed. |
| `slots`, `founders`, `elite_size` | Proposed programs per search including initialization. The defaults are two founders and five distinct elite behaviors. |
| `checkpoints` | Increasing absolute proposal numbers ending at `slots`. Each checkpoint selects the best search-ranked program so far. |
| `max_tokens`, `max_prompt_bytes` | Completion cap per response, default 4,096 tokens. The optional byte limit checks the full serialized model request before sending. The live examples use 65,536 bytes. |
| `budget` | Explicit ceilings on `episodes`, `live_calls` and `completion_tokens`. The planner reserves worst-case usage across the entire matrix. |
| `transcripts` | Recorded mode maps each `task/seed/method` to a file relative to the specification. The task, methods, model settings, scene order and founders must agree. |
| `replay` | Exported by the manager. Contains checksums for the original public reset observations and the expected checkpoint selections and scoring outcomes. Only recorded experiments accept this field. |

### Scene boundaries

- **Search** has one to eight scenes. Only these trials enter the model's feedback and parent ranking.
- **Validation** scores each incumbent after all searches finish. Choose the most successful incumbent, breaking ties by earlier checkpoint. An empty archive earns zero. A runnable program wins a tie with an empty archive.
- **Research** evaluates that selected program once on another development panel. This measures progress between iterations. Repeated inspection makes this panel part of development. Refresh it for a new question and keep the original version.

The manager rejects seeds outside 0–127, overlaps and repeated kit board identities. The [official search, validation and test scenes](../../../benchmarks/splits.json) stay outside these experiments. There is no final-test switch. The [registered runner](../study/README.md) handles main search, validation and the committed selection before testing.

### Edit methods

`unrestricted`, `phase` and `clearance` implement [A–C](../../src/search/REPAIR.md#three-edit-conditions). To include D, add `random` to `methods` and supply `redirect_probability` in each task alongside its three scene lists. Replan the budget for the additional searches. D follows B and draws once when B chooses placement. A separate deterministic draw keyed by task, search seed and proposal slot selects grasp with the specified probability. Retries preserve the original choice.

Use phase-only development histories to estimate the rate of flags among eligible decisions. The rate is undefined with no eligible parents. Report both the chosen probability and the realized frequency. No calibrated rate is available from the Step 6 pilot.

For live comparisons, the manager samples independent founders for each task and seed, then reuses those replies across methods. It continues sharing replies while the complete prior decisions and request hashes agree. A changed permission ends the shared history for that pair. Each method still executes its own programs on matched resets. Identical runs remain in the comparison.

### Local grip measurement check

Run `uv run --locked python -m experiments run experiments/configs/peg-attachment.json` for a no-key comparison on one previously generated program. The [local operator](../../../src/search/variation.py) checks the source hash and varies three numeric settings in pairs. The `postlift` arm keeps the original timing of the grip estimate. The `closure` arm caches the measured pose during closure. The pinned input came from Step 6. These are engineering checks on that single input and do not count as fresh Step 7 searches.

The [next comparison](ATTACHMENT.md#second-comparison-plan) runs with `uv run --locked python -m experiments run experiments/configs/peg-insertion.json`. Both arms continue from the same closure variant. The `direct` arm commands the final position immediately. The `ramp` arm interpolates the position over 12 ticks. Run the jobs sequentially.

The [housing comparison](HOUSING.md) runs with `uv run --locked python -m experiments run experiments/configs/peg-housing.json`. It changes only the grip rule within each pair, with the same wrist observations available to both. The input designs are versioned in the repository. Any of the three runs can start from its configuration alone.

In the [four-program check](HOUSING.md#matched-results), the grip with room for the camera and a wrist refit solved 14/16 additional layouts. [Reproduce the check](HOUSING.md#reproduce-the-checks) from the frozen source hashes. The local sweep changed the controller directly. The live `peg-camera` template instead lets DeepSeek propose the controller and measures potential grasp votes under phase-only editing. Its preflight budget is 276 episodes, 30 requests and at most 122,880 completion tokens. It has not been run.

### Evolve parameters without a key

The [numerical experiment](NUMERIC.md) uses the normal archive, parent selection, first failures and edit permissions. A [local operator](../../../src/search/numeric.py) mutates one parameter of the permitted function. Each job begins with a specified derivative of the same original program. These seeds measure variation in numerical edits and parent selection. They do not measure variation between independently generated controllers.

```bash
export OPENBLAS_NUM_THREADS=1
for start in forward short
do
  uv run --locked python -m experiments plan "experiments/configs/peg-$start.json"
  uv run --locked python -m experiments run "experiments/configs/peg-$start.json"
  uv run --locked python -m experiments verify "runs/experiments/peg-$start" --audit
done
```

The [adaptive comparison](EXPLORATION.md#paired-results) adds `adaptive` only to local numerical experiments and their replays. With zero successful search scenes for the selected parent it follows clearance. Once that parent solves at least one scene, it uses the random control's `redirect_probability` on eligible placement edits. A blank draw in `decisions.csv` means this decision did not use the coin. The archived parent and the current search slot determine which rule applies. This development manager retains its original four live search conditions. The [main study](../study/README.md) adds fresh sampling as a fifth method.

## Inspect the first eligible parent

The [parent audit](../../../studies/experiments/parents.py) reads a completed experiment with a phase-only arm. It verifies the journals and reports all fresh phase-only decisions, then selects the first eligible placement decision per search. It includes zero-yield searches, reports repeated sources and preserves the recommendation to keep placement as well as recommendations to change grasp. Add `--task TASK` for a multi-task run.

```bash
uv run --locked python -m experiments parents runs/experiments/peg-replay
uv run --locked python -m experiments parents runs/experiments/peg-forward \
  --output runs/forward-parents.json
uv run --locked python -m experiments parents runs/experiments/peg-forward \
  --reference runs/forward-parents.json
```

The optional new JSON includes the original source, its hash, public search evidence, reset fingerprints, the predicted decision and two prompts that differ only in which function may change. The tool reconstructs the original placement prompt for model searches. Numerical searches give hypothetical prompts for inspection. No command above contacts a provider or evaluates a child. Review the file before sharing because it contains code and prompts.

In the recorded peg repair pilot, the one phase-only search supplied **no eligible parent**. Its flag rate is undefined. Across the two numerical starts, the five phase-only searches per start yielded one distinct first parent per start. All five forward selections were flagged and none of the short selections were. These repeated selections cannot estimate the flag rate for independently generated controllers. The [paired-edit protocol](../../PROTOCOL.md#step-8-paired-edits) requires fresh parents and a separate plan for scoring children.

## Compare edits from one parent

The [Step 8 study](MECHANISM.md) used [24 independent searches](../../../studies/experiments/configs/peg-mechanism.json) under a [prospective plan](MECHANISM_PLAN.md). Its [paired design](../../../studies/experiments/designs/paired-mechanism.json) assigned two edits per permission on eight layouts for each of the 18 eligible parents. Open the [paired comparison](results/discovery/paired/index.html) locally to review the code, diffs, failures and physical measurements. The [insertion viewer](results/discovery/insertions/index.html) shows successes from the parent collection. The [reproduction guide](../report/README.md#matched-peg-edits) uses the committed journals without contacting DeepSeek.

The [Step 8 protocol](../../PROTOCOL.md#step-8-paired-edits) asks whether geometry predicts when a grasp edit beats a placement edit. The [paired-edit template](../../../studies/experiments/designs/paired-peg.json) references a separate [phase-only collection](../../../studies/experiments/configs/peg-collection.json) with four seeds. Both files illustrate the workflow below.

Run this preflight offline. It checks the collection budget and the worst case in which all four searches supply an eligible parent. The eight scoring layouts must be disjoint from all three collection panels, including board identities for kits.

```bash
uv run --locked python -m experiments branches plan experiments/designs/paired-peg.json
```

| Stage | Maximum episodes | Maximum live requests | Maximum completion tokens |
|---|---:|---:|---:|
| Four searches with ten proposals each | 368 | 40 | 163,840 |
| Up to four parents with two children per editable function | 160 | 16 | 65,536 |
| Combined | 528 | 56 | 229,376 |

**The commands with `--live` can incur charges.** The first run collects parents. The next two commands work offline. Freezing checks the sampling specification and re-derives the exact cohort from the journals. It saves the source, prediction, evidence and both prompts for each parent in `design.json`. All branch requests use the same parent and evidence, with the permitted function as the sole change between the prompts.

```bash
uv run --locked python -m experiments run experiments/configs/peg-collection.json --live
uv run --locked python -m experiments parents runs/experiments/peg-collection \
  --output runs/peg-parents.json
uv run --locked python -m experiments branches freeze experiments/designs/paired-peg.json \
  runs/experiments/peg-collection --reference runs/peg-parents.json \
  --output runs/branches/peg
```

Check the frozen group sizes against the sampling plan. The optional `min_unique_per_group` sets the minimum count of distinct parent sources in each group before any child request. The example uses one to demonstrate the check. This is too small to estimate variability. If the threshold is missed, `freeze` preserves the cohort and reports `minimum_met=false`. The run command refuses to bill. Omitting the field or setting it to zero allows exploratory runs with one group.

The runner includes every first eligible parent. It records searches with no eligible parents, and repeated source hashes remain visible in the group counts. The separate `runs/branches/` directory keeps this analysis outside the search dashboard.

```bash
uv run --locked python -m experiments branches run runs/branches/peg --live
uv run --locked python -m experiments branches verify runs/branches/peg
```

The runner randomizes the request order within each parent using the design seed. Every child starts from the original source. Generation finishes before any scoring. Use `--stop-after N` to pause at an absolute number of child requests. Repeat the run command without the bound to resume. A missing reply stays charged and is never resent. The offline verification command checks the sealed evidence and recomputes outcomes, charges and estimates from the journals.

For publication use [the prediction and replay tool](../../../studies/report/mechanism.py) to record the full design digest and every search's first eligible decision before generation. The verifier compares them with both archived studies. Unfinished runs require their original code. A completed study can be audited after a revision if the same decisions, scores and costs reconstruct exactly.

**Reading `results.json`.** Each candidate has a status and list of solved layouts. Each parent has the two rates, their difference, changes from the unchanged parent and counts of failures recovered and successes lost. Invalid edits, duplicate children within the same parent and failed proposals retain their assignments and score zero. The same source selected by different searches gets a fresh set of edits for each search. If any reply or scoring batch is interrupted, the budget record remains available and the overall estimates are withheld.

The reported interaction is the mean grasp advantage among flagged parents minus that among unflagged parents. A positive interaction can coexist with a negative grasp advantage in both groups. Inspect both means. The unflagged group includes uncertain diagnoses. Its `inconclusive_only` subset contains parents with no `redirect` or `not_blocked` result on placement failures. With no parent in either group the interaction is undefined. With at least two parents in **each** group, 10,000 bootstrap draws resample whole parents separately within groups. Shared sources and layouts restrict how far the results generalize.

## Recover a controller

`export` writes the validation-selected source, including the phase driver, to a new Python file. It accepts a sealed experiment directory or the published numerical tables. The command needs no API key or simulator. For a sealed run it checks the evidence digest and the selected source hash. For a published numerical study it reads the matching `-checkpoints.csv` and `-lineage.csv` files, recomputes validation selection, reconstructs the program from the pinned ancestor and checks both source hashes. The tables must stay together.

```bash
uv run --locked python -m experiments export runs/experiments/stack-replay \
  --job StackCube-v1/202601/legacy --output runs/stack-controller.py
uv run --locked python -m experiments export experiments/results/peg-forward-runs.csv \
  --job PegInsertionSide-v1/804/clearance --output runs/peg-controller.py
```

Use the [isolated evaluator](../../DEVELOPMENT.md#try-a-selected-peg-controller) for the exported policy. A source hash checks consistency with the result. It cannot certify unfamiliar Python code for execution on the host. A job with no selected program has no source to export.

## Budget and recovery

For each task and seed, reserve `methods × (slots × search scenes + checkpoints × validation scenes + research scenes)` episode slots. The live request ceiling per group is `founders + methods × (slots − founders)`. Multiply it by `max_tokens` for the maximum completion reservation. These limits cover completions. Input token counts and wall time are measured. Pricing depends on the provider. Shared responses count toward each method's attributed tokens, with a single actual request.

A plan that exceeds a ceiling fails before creating a run. Rejected, duplicate and interrupted proposals consume their assigned slots. An oversized request stops before provider access. The frozen design cannot be changed in place. Start a new experiment to change a constraint.

**These commands can incur API charges.** Add a key to the [ignored local file](../../../.env.example) first. The plan command remains offline.

```bash
uv run --locked python -m experiments plan experiments/configs/peg-quick.json
uv run --locked python -m experiments run experiments/configs/peg-quick.json --live --stop-after 4
uv run --locked python -m experiments resume runs/experiments/peg-quick --live
```

`--stop-after` is an absolute proposal count across all jobs in the printed order. Stopping at the total also runs scoring. Prefer a scheduled stop between slots. Each experiment has one writer. Resume uses saved inputs and verifies the implementation and lockfile. A missing reserved search stops recovery. Restore its original journal before retrying.

If the process lost a live reply, resume charges the attempt with unknown usage and skips resending it. Interrupted simulator attempts consume budget. Incomplete panels receive zero credit and the report labels the evidence incomplete. An interrupted or divergent recorded search can fail its exact decision check. Start a new recorded run in a fresh directory for an independent attempt at exact reproduction.

Active time sums measured sessions and excludes pauses and report rendering. The manager checkpoints it between newly completed episodes and after each proposal or scoring panel. After a sudden stop the next session preserves the last checkpoint and marks elapsed time as a lower bound in the report and dashboard. Earlier versions measured complete sessions or batches only.

The fixed comparisons also support `--stop-after N`. Here `N` counts **charged simulator episodes** from the beginning of the comparison. The main manager counts proposals and the paired-edit runner counts requests. A planned stop writes the raw records, closes the clock and defers the final summary and reference check until completion. Resume in the same checkout with the same arguments and `--resume`, omitting `--stop-after` or increasing it. The [square comparison](SQUARE.md#reproduce-the-comparison) gives an example. A forced interruption during an episode still consumes that assignment under the [missing observation rules](EDITS.md#reproduction).

## Use the research record

A completed directory includes the following files. Keep the whole directory for verification. The local `runs/` tree is ignored by Git.

| File | Contents |
|---|---|
| `manifest.json`, `inputs.json` | Design, job order, budget, Git revision and dirty status, code and split fingerprints, runtime versions, visible GPU details and frozen responses for recorded runs |
| `searches/`, `panels/` | Individual search journals, isolated source, scoring trials and reset references. These contain evaluator-only measurements. |
| `results.json` | Evidence digest, individual outcomes, private milestone counts, per-method estimates, paired differences and accounting |
| `timing.json` | Active seconds, whether a session is open and whether any session ended without a final checkpoint |
| `report.md`, `*.svg` | Summary, failure reasons, eligibility rates and per-task plots |
| `runs.csv`, `checkpoints.csv`, `decisions.csv` | One row per search, checkpoint or fresh edit decision. The last file appears only when there are decisions. |
| `search.csv` | One row per allocated search scene. Includes attempt status, outcome, steps, ranking progress, first failure, hold and clearance evidence, IK calls, and action and reset hashes. A missing outcome with `attempted=1` records an interrupted attempt. Only complete proposals with `status=evaluated` enter the archive. |
| `panels.csv` | Every assigned validation and research scene with the selected program, outcome, credited score, steps and hashes of the actions and reset. Missing trials have blank outcomes. Empty and interrupted panels earn zero, including any trials completed before interruption. |
| `variants.csv` | For the fixed-parent sweep, the parameters, source hash, status and solved scenes of every variant. |
| `lineage.csv` | For numerical searches, each proposal's parent, edit permission, actual function changed, four parameters, source hash, status, successes and best search rate so far. |
| `replay.json`, `transcripts/`, `panels/<task>/starts/*.bin` | A portable recorded configuration, model responses and public reset observations for complete runs. Preserve their relative paths. |
| `conclusion.json` | Optional interpretation linked to the exact result. Can be written once. |

A finished run can be verified, rendered and compared without model access. `history` lists immediate children of a directory and reads their progress. `verify` checks the evidence digest. Checksums detect accidental changes and are not signatures. Use the original checkout for resuming unfinished searches. Earlier private journals from Steps 5 and 6 remain tied to their [original commits](../../RESULTS.md#what-was-built). Their published transcripts are portable.

For an uninterrupted run, `verify RUN --audit` performs a second, read-only check. It rebuilds native success counts and the selected programs from episode journals, checks matched reset fingerprints, edit permissions, action and state counts, and recalculates the aggregated statistics and cost ledger. Invalid proposals retain their charged budget. The `successes` total covers **all** executed episodes, including repeated checkpoint evaluations. Use the research panel for comparisons. This audit needs compatible analysis code and no GPU. Testing the recorded physics still requires a replay.

```bash
uv run --locked python -m experiments verify runs/experiments/stack-replay --audit
```

Use `replay RUN --job TASK/SEED/METHOD --scene N` to reexecute the selected source in isolation and check the recorded actions and physics state at every step. Choose a completed research scene from that job. Add `--video FILE.mp4` to capture a new video. This uses the simulator twice and does not change the report or add a new observation. See the [verified peg examples](ATTACHMENT.md#reproduce-the-diagnostic-evidence).

An exported replay reruns the simulator. It checks the physical state, depth, camera calibration and joint observations at reset and reuses the saved public frame. The existing [reset check](../../../src/search/resets.py) allows at most eight RGB channels to differ by one level. Raw differences stay in the local journal. Only search frames enter the search folders. Replay checks every search decision, the selected programs and the actions and outcomes on both scoring panels before writing a completed result.

```bash
uv run --locked python -m experiments history runs/experiments --json
uv run --locked python -m experiments report runs/experiments/stack-replay
uv run --locked python -m experiments run runs/experiments/stack-replay/replay.json \
  --output runs/experiments/stack-check
uv run --locked python -m experiments compare runs/experiments/stack-replay runs/experiments/stack-check
```

For the next iteration, use `compare OLD NEW` to compare corresponding methods. Add `--json` for paired validation and area statistics. Differences use matching scene panels, reset evidence, seeds, checkpoints and search settings. Incompatible runs appear side by side without a paired estimate. The comparison flags different founder programs. A replay adds no independent search evidence.

Use `paired RUN [RUN ...] --method NAME` to compare methods **within** a planned experiment or set of starting conditions. Add `--task TASK` for a multi-task run. The manager verifies each experiment, checks the schedule and generator, checks matching founders within each seed and checks reset fingerprints across all runs, seeds and methods. Interrupted panels and missing jobs prevent pooling. An empty archive keeps its assigned zero. With multiple runs the analysis averages their scores equally within each seed before subtracting controls and resampling seeds. Choose the set of runs in advance. A copied directory or an offline replay supplies no new evidence.

```bash
uv run --locked python -m experiments paired \
  runs/experiments/peg-forward runs/experiments/peg-short --method clearance
```

The Markdown table reports paired wins, ties and losses over seeds. Add `--json` to get per-method scores, differences, per-seed values, means and intervals for the research rate, validation rate and normalized area. The numerical search chart uses its middle panel for best search success because its token cost is zero.

Record an interpretation after inspecting the raw evidence. The following example describes the observed peg replay. Use it only with matching results.

```bash
uv run --locked python -m experiments conclude runs/experiments/peg-replay \
  --analysis "The selected parent never executed placement." \
  --finding "The restricted requests matched and no grasp edit was triggered." \
  --next-hypothesis "Varying the timing of transport will produce eligible placement failures."
```

## Statistics

The independent observation is a complete search. Each condition gets one observation per search seed, including zero scores. The paired difference subtracts the chosen baseline within the same task and seed. The manager reports the equal-weight mean of both ManiSkill tasks when both are present. ToolHang stays separate.

The area measure starts at zero and integrates the best validation rate by trapezoids over charged search episodes, divided by the full search budget. The second curve uses mean attributed token cost at each checkpoint. The 95% intervals use 10,000 deterministic bootstrap draws of search seeds on fixed scene panels. One search gets no interval. Small samples and identical outputs can give unreliable or collapsed intervals. Treat these development summaries as exploratory.

`Eligible` means B selected placement. `Flagged` means C would change the grasp. `Redirected` counts the actual chosen grasp edits on eligible decisions. The manager excludes retries from these counts, reports unique parents by source hash and keeps runs with zero opportunities. The flag and redirection rates divide by eligible decisions. The cost per distinct eligible parent includes all charged proposals or search episodes for that method and task. These ratios are undefined with zero opportunities.

`decisions.csv` includes the parent program hash, phase execution counts, first failures, stable holds, geometry checks, alternative IK calls and time. A parent can be selected repeatedly, so use `runs.csv` to sum actual costs. When the relevant methods are present, the report includes paired differences between clearance and each control. A low flag rate may explain a small observed effect. It cannot establish that the rule works.
