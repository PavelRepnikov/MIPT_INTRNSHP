# Development report

[Read the paper](development.pdf) · [First 30 searches](../experiments/NUMERIC.md) · [Next 48 searches](../experiments/EXPLORATION.md#paired-results) · [Videos and tables](../experiments/results/)

This is a draft research report for the [MIPT assignment](../test_task_evolve%20%283%29.pdf). It separates [autonomous DeepSeek search](../docs/RESULTS.md) from [controlled changes to one generated controller](../experiments/HOUSING.md), [numerical evolution](../experiments/NUMERIC.md), [single edits](../experiments/EDITS.md) and a [second look at the opening](../experiments/REOBSERVATION.md). All experiments used development layouts. The [study protocol](../docs/PROTOCOL.md) describes the remaining independent searches and final evaluation.

## Verify the numbers without simulation

```bash
uv run --locked python -m report.verify
```

The [verification script](verify.py) ranks the published search trajectories, reconstructs the distinct-behavior archive, redraws each parent and checks the editable phase against per-layout evidence. It regenerates each numerical proposal from the published settings and random streams. It checks the source hashes, checkpoint winners, charged budgets, action counts and IK counts. It requires identical action hashes and outcomes for repeats of a program on the same layout. It recomputes the validation curves, mean differences and paired bootstrap intervals from the CSVs.

The same command checks the [interrupted second measurement](../experiments/REOBSERVATION.md#results) and re-estimates the opening in the [17 public camera frames](../experiments/results/peg-occlusions.npz) with missing initial targets. It compares all 112 control histories across the two measurement studies and checks for unexpected changes outside the inferred targets. To print individual center estimates in millimeters, run `uv run --locked python -m report.occlusions`.

These checks establish consistency of the published records. Recomputing diagnoses for entire trajectories requires the original observation sequences. The full [journal audit and physics replay](../experiments/README.md#use-the-research-record) cover different levels of evidence.

## Autonomous discovery journals

The [discovery archives](../experiments/results/discovery/) contain original requests, recorded replies, source, reset frames, episode journals and checksums from development runs. Candidate code is untrusted. Keep it inside the isolated evaluator. A journal contains evaluator diagnostics for auditing. Neither those private records nor the API key are available to generated policies.

Run this from the repository root for a **single offline check of the published autonomous studies**. No key or simulator is needed.

```bash
uv run --locked python -m report.autonomous
```

The [verification script](autonomous.py) checks the released configurations, journals and outcomes. It rebuilds each model request from the history available then, applies the response to a temporary copy of the original parent, checks the edit and matches the stored source or reason for rejection. It compares all [search rows](../experiments/results/discovery/searches.csv), [progress curves](../experiments/results/discovery/curves.csv), the [cost ledger](../experiments/results/discovery/costs.csv) and the [interactive dashboard](../experiments/results/discovery/searches.html) against the journals. Keep model-generated actions separate from post-study measurements.

With the full local Git history, add `--history`. The [provenance check](provenance.py) recomputes the original source, dependency and scene split hashes directly from each recorded commit. It never imports an earlier implementation. These checks can establish consistency with a versioned design and saved replies. They cannot establish server-side randomness or the time at which a model actually received a request.

The [offline checker](evidence.py) validates a fresh extraction against the manager's evidence digest and recomputes scores, selection, decisions, timing and costs. Verification does not call DeepSeek or start a simulator. It cannot confirm that a physics trace is genuine. For an independent check, repeat the recorded study on the pinned simulator. The second command leaves the verified files in a new directory.

```bash
uv run --locked python -m report.evidence verify experiments/results/discovery/assembly-probe.tar.xz
uv run --locked python -m report.evidence verify experiments/results/discovery/assembly-probe.tar.xz --extract runs/check-assembly
uv run --locked python -m experiments report runs/check-assembly
```

To repeat the [D2 search](../benchmarks/ASSEMBLY.md#autonomous-integration-trial) from saved replies, use the extracted `replay.json`. This runs the simulator without provider access. The manager checks the recorded requests and outcomes, including the selected checkpoint, hashes of actions and reset matching. Choose new output paths for subsequent runs.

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

[Per-search analysis](discovery.py) reads the phase-only archives. It counts retries, fresh decisions, eligible selections and distinct first parents separately. For peg insertion it additionally estimates the two equivalent vertical wrist turns at reset using RGB-D and forward kinematics. Jaw-angle errors are available on a subset of failures. The output preserves their denominator.

The [cost ledger](../experiments/results/discovery/costs.csv) distinguishes assignments from attempts and completed episodes. A rejected proposal uses its assigned budget. A simulator attempt can stop before it writes a result, and a completed episode from an incomplete batch can earn zero credit. A proposal cell in the [dashboard](../experiments/results/discovery/searches.html) counts credited placement arrivals. The search-level diagnostics in `searches.csv` include all saved trials. The `unscored_trials` column gives the number from interrupted batches.

The [phase-only episode table](../experiments/results/discovery/episodes.csv) gives every assignment in search, validation and research scoring. Match a row by study, task, search seed, panel, checkpoint if applicable, proposal number and scene. `driver_place_steps` counts commands attributed to placement. `observer_place` indicates that the public observer detected arrival for the object in the diagnosis. Validation and research omit the observer. The private milestone columns give the first action at which the evaluator recorded the event. An empty field can indicate an absent event, unavailable measurement or unexecuted trial. Check the task, status and execution columns first. Only the `success` column gives native credit.

Compare program hashes in `policy` when checking what the manager used on each panel. The `exception` field reports a worker fault where available. Heights in `lowest_tool_mm` come from forward kinematics. Nearest tool offsets use the axes and center of the sensor estimate at pickup. The [observer](../search/repair/tracking.py) reports them during approach failures and adds jaw angle for the peg. Where the peg observer attempted an entry check, `entry_tick` records its time. A stable hold by itself is insufficient to vote. The `clearance` field gives the outcome of that check.

For example, rebuild one pilot with the optional forecast using

```bash
mkdir -p runs/checked
uv run --locked python -m report.discovery experiments/results/discovery/peg-symmetry.tar.xz \
  --csv runs/checked/searches.csv --curves runs/checked/curves.csv \
  --episodes runs/checked/episodes.csv --project 24
```

### Interrupted search evidence

During [the fifth peg pilot](../experiments/FEASIBILITY.md#fifth-pilot-plan), the simulator stopped during proposal 8 of search 746. The reply was already on disk. The manager retained the first five episode journals and a marker for the next layout. The [archive checker](evidence.py) checks this prefix, the next seed, zero credit and the remaining reservations. The interrupted study has `replayable=false`, no full transcript and a lower bound on active time. The ordinary `experiments verify --audit` and `experiments parents` commands still require complete evidence. The read-only analysis accepts a documented interruption for feasibility estimates.

Run the [individual proposal check](recheck.py) on the same simulator to compare the original five traces and repeat the three additional executions in the [verification record](../experiments/results/discovery/peg-symmetry-recheck.json). The check uses the archived program and its reset frames. It compares actions, state hashes, outcome, feedback and solver counts, excluding elapsed time and the machine-specific raw capture hash. It cannot retroactively give a program search credit. No API calls are made.

```bash
uv run --locked python -m report.recheck experiments/results/discovery/peg-symmetry.tar.xz \
  --job PegInsertionSide-v1/746/phase --slot 8 \
  --reference experiments/results/discovery/peg-symmetry-recheck.json
```

Use `--scene 0 --video runs/check.mp4` in place of `--reference …` to record a trace from a single previously saved scene. Use a new destination. The replay stays in the isolated worker and never imports the proposed code in the reporting process.

### Checking every saved execution

The [search replay tool](replay_searches.py) checks all **completed** search, validation and research episodes in a search archive, including failed programs and recorded trials from a partial batch. It first rebuilds requests and programs offline. Then it executes the programs inside the worker on the saved public reset frames. The original and repeated traces must match in every action, state hash, outcome, milestone, driver tag, diagnosis and solver count. The fingerprint excludes elapsed time and the raw capture before the [reset rounding check](../search/resets.py). It retains the hash of the observation the program actually received.

For a small check on the GPU, run

```bash
uv run --locked python -m report.replay_searches \
  experiments/results/discovery/assembly-probe.tar.xz \
  --work runs/verify-assembly --output runs/assembly-replay.json
```

Pass one or more original search archives. For paired edits use the separate [matched replay](mechanism.py). The optional `--work` path preserves completed checks per search and ties them to the code, original evidence and trajectory hashes. Reuse it to resume after a stop. A fresh directory reexecutes all trials. Use the optional `--reference` instead of `--output` to require agreement with an earlier receipt. Verification consumes simulator time and makes no requests to the model.

## Sensitivity to layout choice

The original intervals resample paired search seeds while holding the eight scoring layouts fixed. We asked two additional questions after observing the results. How much does the mean change when we remove each layout in turn? How much does the spread change when we resample both seeds and layouts? All numbers below are differences in percentage points, first method minus second.

| Study and comparison | All layouts | Range after omitting one layout | Seed-only 95% interval | Joint 2.5th to 97.5th percentiles |
|---|---:|---:|---:|---:|
| Initial, clearance minus phase only | +33.75 | +31.43 to +38.57 | +27.50 to +40.00 | +18.75 to +46.25 |
| Initial, clearance minus random | −12.50 | −14.29 to −10.00 | −23.75 to +1.25 | −31.25 to +3.75 |
| Follow-up, adaptive minus random | 0.00 | −1.79 to +1.79 | −3.91 to +3.13 | −7.81 to +6.25 |
| Follow-up, adaptive minus clearance | −3.91 | −4.46 to 0.00 | −7.03 to −0.78 | −14.06 to 0.00 |

Omitting any single layout preserves both rankings in the initial comparison. The adaptive tie with random conceals opposite effects on layouts 16 and 18. Removing layout 16 shifts the adaptive result to +1.79 points against random and exactly zero against clearance. Removing layout 18 changes the adaptive result to −1.79 points against random.

The `sensitivity` section of `python -m report.verify` includes the layout IDs and every leave-one-out value in that order. The [calculation](verify.py) averages the two fixed starts in each seed and layout pair. Each of 10,000 replicates draws a list of search seeds and a separate list of layouts with replacement, both of their original lengths. Every method and start sees the same draws. The calculation uses NumPy's default generator with seed 20261214, restarting for each study. This post-hoc check quantifies sensitivity within a small set of observed layouts and controllers. It leaves the original comparisons and selection decisions unchanged.

## Replay distinct trajectories

The [replay tool](replay.py) rebuilds the numerical controllers and evaluates them in the [isolated simulator](../README.md#install). The first command checks the published tables and prints the required episode count without loading the simulator. The next two run a short check and then finish the remaining episodes.

```bash
export OPENBLAS_NUM_THREADS=1
uv run --locked python -m report.replay
uv run --locked python -m report.replay --output runs/numeric-check --stop-after 4
uv run --locked python -m report.replay --output runs/numeric-check --resume
```

Each distinct pair of controller and scene runs once. During the original searches and scoring, every allocation ran separately. We collapsed repeats for this verification only after checking that the recorded trajectories agreed. Across both numerical comparisons **5,304 assignments reduce to 896 distinct pairs**, covering 71 programs and 87,047 actions. The [interrupted forward run](../experiments/EXPLORATION.md#technical-interruption-before-any-scoring) is checked separately.

On a clean checkout of `733b2ab`, we stopped after four episodes, resumed to completion and checked the completed journal again. All **896 trajectories matched**, including 87,047 commands and 87,943 physical state hashes. The measured replay used 1,046.80 active seconds. The complete journal check started no further simulation. This extra verification is separate from the study cost below.

The [reference digests](../experiments/results/peg-trajectories.json) cover every command and physical state hash, reset observations delivered to the controller, native outcomes, phase traces, diagnoses and IK counts. They exclude timing and the raw capture fields used to check sparse RGB rounding. A different GPU or simulator stack can change a digest. A mismatch stops the check and leaves the episode in the output directory. Resuming verifies completed episodes before starting the simulator.

With the original local journals, `uv run --locked python -m report.replay --journals runs/experiments` checks every assignment against the corresponding reference. A fresh checkout needs only the committed files for the three commands above. Verification runs are extra computation and contribute no additional samples to the estimates.

## Rebuild the PDF

Use the [project environment](../README.md#install) and put [Tectonic](https://tectonic-typesetting.github.io/) on PATH. The recorded build used Tectonic 0.17.0. From the repository root run

```bash
uv run --locked python -m report.build
```

The build downloads the [ICML 2025 style archive](https://media.icml.cc/Conferences/ICML2025/Styles/icml2025.zip), checks its SHA-256 digest and unpacks four style files in a temporary directory. Tectonic fetches and caches its own TeX packages and fonts on first use. Supply the same archive with `--style path/to/icml2025.zip` to reuse a local copy. With those dependencies cached, the build runs offline. Use `--output runs/paper.pdf` for a separate PDF. The paper uses the template for formatting only.

The [article](study.tex) contains the text and interpretations. The [builder](build.py) checks the per-seed research counts against the [initial](../experiments/results/peg-paired.json) and [adaptive](../experiments/results/peg-adaptive-paired.json) paired comparisons and writes the numerical tables. It extracts the final frames from three grip videos and two opening videos. The [figure code](figures.py) reads checkpoint records, the frozen single-edit design and results, the per-seed adaptive differences and the public camera measurements on layout 20. These steps require no simulator, GPU or model key.

## Reconstruct the costs

The [cost table](../experiments/results/peg-costs.json) records the original machine's timings. The figure and table inputs in Git suffice to render the paper. To extract costs from a fresh reproduction, complete all seven local [manager experiments](../experiments/README.md) using the same output names. These are the three initial grids and four numerical runs. Also run the [four-program comparison](../experiments/HOUSING.md), [single edits](../experiments/EDITS.md), [second measurement](../experiments/REOBSERVATION.md#reproduce-the-comparison) and [lower-edge estimate](../experiments/SQUARE.md#reproduce-the-comparison). Then run

```bash
uv run --locked python -m report.costs --runs runs > runs/peg-costs.json
```

The planned comparisons use 6,640 slots. Three interruptions each left one charged assignment without an observation. We recorded the [single-edit interruption](../experiments/EDITS.md#interruption-and-treatment-before-continuation), the [adaptive forward interruption](../experiments/EXPLORATION.md#technical-interruption-before-any-scoring) and the [missing opening observation](../experiments/REOBSERVATION.md#interruption-and-treatment). Separate verifications added 272, 1,632 and 224 slots, bringing the total to 8,768. The extra runs contribute no independent samples. An uninterrupted run has just one row per design. Expect wall times to vary. Other diagnostic replays, video capture and software tests are outside the cost table.

On the original machine `uv run --locked python -m report.edits` checks all 271 observations against the verification using the local `runs/peg-edits`, `runs/peg-edits-continuation` and `runs/peg-edits-verification` journals. The checks cover resets, outcomes, all recorded actions and all physical state hashes. The committed summary keeps one digest per program. The [reproduction commands](../experiments/EDITS.md#reproduction) use the frozen plan to regenerate the complete panel directly.

The corresponding checks for the adaptive and opening comparisons are `uv run --locked python -m report.repeat` and `uv run --locked python -m report.opening`. These use the original interruption snapshots in `runs/interrupted`. A clean checkout can reproduce the complete designs directly.
