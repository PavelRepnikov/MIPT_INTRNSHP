# Reproduce the autonomous discovery pilot

> [Current setup](../../docs/REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.Review archives already use those paths.

[По-русски](START_RU.md) · [Study design](PROTOCOL.md) · [Additional diagnostics](OBSERVATIONS.md) · [New experiments](LAB_RU.md) · [Installation](../../docs/DEVELOPMENT.md#install)

Run the commands below from the repository root. **Recounting, replaying and using a saved controller cost zero DeepSeek calls.** No API key is needed. The files under `discovery/` are canonical. `docs/discovery/` mirrors the published documents, movies and linked data. The raw archives have one copy under `discovery/evidence/`.

## Quick check without packages or a GPU

```sh
python3 -I -S discovery/check.py
python3 -I -S discovery/check.py --replays
```

This independent counter uses the Python standard library. It follows the registration and four receipts, checks the prompts of the independent draws, reconstructs the exact controller bytes from the model replies, repeats training and validation selection, and counts all test assignments. It reads generated code as text. With `--replays` it also recounts both follow-up panels from the episode identities and result tables. It does not rerun physics. A file digest detects inconsistencies within the release. Git history supplies the order of the recorded decisions.

## Review on another machine

The [offline reader](index.html) works directly from the checkout. To take it to another computer, build a ZIP in a clean checkout after installing the locked Python environment.

```sh
review=$(mktemp -d)
.venv/bin/python -m discovery.release --out "$review/pilot.zip"
.venv/bin/python -m discovery.release --raw --out "$review/pilot-evidence.zip"
```

Unpack one archive and open [`START_HERE.md`](../../START_HERE.md) for a guided tour, or open `discovery/index.html` in a browser. The ZIP contains the original assignment, the discovery reader, its videos, the paper, the tables, the standalone counter and the linked engineering viewers. The larger variant also contains the compressed discovery journals, signal streams, closed-loop repeat records and reference episodes. From the extracted root run `sha256sum --check --quiet SHA256SUMS` and the independent counter above. For full reconstruction and links from the technical guides into installation instructions or source code, use the repository. The archive is a portable review copy.

## Full audit of the saved data

Use Python 3.12 and the locked dependencies from the [setup guide](../../docs/DEVELOPMENT.md#install). Use a checkout with the full Git history for the order checks. After `uv sync --locked --python 3.12`, use the installed interpreter directly. The commands in this section do not start a simulator.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
work=$(mktemp -d)
py=.venv/bin/python
"$py" -m discovery verify
"$py" -m discovery plan
"$py" -m discovery prompt peg
"$py" -m discovery.evidence --verify all
"$py" -m discovery.evidence --restore "$work/pilot"
"$py" -m discovery.status --root "$work/pilot"
"$py" -m discovery audit --root "$work/pilot"
"$py" -m discovery.results --root "$work/pilot" --verify
"$py" -m discovery.lineage --verify
"$py" -m discovery.feedback --verify
"$py" -m discovery.progress --verify
"$py" -m discovery.structure --verify
"$py" -m discovery.reference --root "$work/pilot" --verify
"$py" -m discovery.readings --root "$work/pilot" --verify
"$py" -m discovery.settling --root "$work/pilot" --verify
"$py" -m discovery.runtime --root "$work/pilot" --verify
"$py" -m discovery.runtime --sample-cpu --root "$work/pilot" --verify
"$py" -m discovery.movies --root "$work/pilot" --verify
"$py" -m discovery.movies --revisions --root "$work/pilot" --verify
"$py" -m discovery.movies --retries --root "$work/pilot" --verify
"$py" -m discovery.physics --verify
"$py" -m discovery.closed_loop --root "$work/pilot" --verify
"$py" -m discovery.estimates --root "$work/pilot" --verify
"$py" -m discovery.remeasure --root "$work/pilot" --verify
"$py" -m discovery.visibility --root "$work/pilot" --verify
"$py" -m discovery.view --verify
```

Use a new destination for restoration. The archive reader checks the file list and hashes, extracts only expected journal paths and reconstructs each decision before installing the restored directory. `--through prefix` restores only the first stage. `discovery audit prefix --root "$work/pilot"` then audits that stage. For a history-free snapshot use `discovery audit --snapshot --root "$work/pilot"`. This skips Git order checks. Some publication tools require full history.

The audit rebuilds the prompts for all branches, checks model replies, decisions, action limits, pairing and the receipt for each stage. The movie check verifies selection, file hashes and frame counts. The camera check binds recorded helper calls to their sampled episodes. Rechecking physical states or remeasuring helper usage requires the simulator. The live model is stochastic and has no role in this reconstruction.

## Repeat every recorded trajectory

This is a **separate simulator audit**, with zero new scores. It needs the restored directory from the previous section, the graphics drivers and the recorded simulator versions. The checker rebuilds the journal, checks the original policy and episode identifiers and runs each distinct action sequence once. It never evaluates model source.

```sh
"$py" -m discovery.physics --root "$work/pilot" --work "$work/checkpoints" --workers 4
```

We replayed all 5,344 pilot episodes and 128 additional reference episodes. The [coverage receipt](physics.json) records 2,604,157 commands and 2,609,629 matching state digests, including resets, in 275.2 active minutes with four workers. The checker compares the initial layout, matched reset frame, every state digest, milestones and native termination. For the 886 worker exits there is no recorded action for the failed call. It verifies all preceding commands, then checks that the episode did not finish normally. This cannot reproduce the original process exit or certify the controller on a different computer.

To pause, create `PAUSE` in the checkpoint directory. Let the active episodes finish. Move the file aside and rerun the same command with the same checkpoint directory to resume. Checkpoints bind to the evidence and verifier. A new run can use a fresh path. `--verify` only checks the published receipt and expected coverage offline.

## Repeat the decisions from model source

The separate [closed-loop check](CLOSED_LOOP.md) **runs the original Python programs**. Use the same isolated evaluator as the main study. A fresh worker receives the exact source, a paired public reset and observations from its own simulated motion. Each command comes from the program. No later frames or actions from the old episode are used to drive the robot.

```sh
"$py" -m discovery.closed_loop --root "$work/pilot" --work "$work/closed" --workers 1
```

This check covers every primary local and archive test case and every pilot success. Of 1,024 primary assignments and 62 successes across all stages, 24 overlap. The 1,062 cases include original execution faults. Allow several hours. Pause and resume as above. If you see a difference, inspect the corresponding `.json` checkpoint. A repeat is a measurement of reproducibility. It never replaces the earlier score.

**Observed agreement.** All 1,062 cases ended with the same outcome, including the original errors. Of those, 1,060 also met the full match criterion. Each of the 62 successes reproduced every command and state (34,666 actions). The primary panel matched fully in 1,022 of 1,024 cases. There were no rounded reset channels in this replay. The full panel had 605,777 original commands and 605,743 on repetition.

| Test task and layout | Program | Commands in pilot | Commands on repetition | First differing action index | First differing state index |
|---|---|---:|---:|---:|---:|
| Kits index 96 | `kits-local-10.1` | 155 | 139 | 139 | 140 |
| Kits index 96 | `kits-prefix-04.0` | 156 | 138 | 138 | 139 |

[See the original motions](index.html?task=kits&arm=transfer&turn=4&v=0&panel=remeasure&scene=96&frame=1#replay). The first difference in each pair is a missing suffix. All actions and states up to that point match. All four executions reported `CandidateExited`. These records do not establish why the workers stopped at different steps.

**Timing.** The host job resumed after two interruptions with 82 and 548 completed checkpoints respectively. Both sessions exited with status 143. The reason is unknown. We reused every completed record. The `partial` clock in the [run report](closed_loop.json) accumulated 17,279.28 seconds. Treat it as a lower bound for this check alone. The pilot and the saved-command audit retain separate complete clocks. The two audit jobs overlapped.

The published [comparison table](results/closed_loop.csv) lists every selected record once. The action and state difference indices start at zero. State zero is the reset. A blank difference index means the sequences match. `match` also requires matching event times, completion flags, the outcome and diagnostics. `same_success` checks only the binary task result. The compressed `evidence/closed_loop.json.xz` keeps a digest, timing and capture record for each repeat. A matching episode can be reconstructed from its original and those fields. A discrepancy stores the new result in full. The `--verify` option rebuilds the results, checks the digests and repeats the comparisons offline.

## What did a second look reveal?

The [reset check](SENSOR_CHECK.md) examined all 600 public reset observations. The first object in [the table](results/estimates.csv) is the peg, loose piece, insert or frame. The second object is the cap or wrench where present. We require both assembly poses and accept the opening from either measurement. For ToolHang we require both poses and the frame socket. The wrench has no target estimate by design. A returned field can be wrong.

The offline `estimates --verify` command recomputes all 600 measurements. It checks lengths, counts and reset values of the two stored streams on kit layout 96. Use `--repeat` to remeasure every frame of the two original trajectories. The [separate follow-up](REMEASURE.md) includes all 38 primary assignments with no target at reset. Its offline verifier binds each recorded call and return line to its original trial, rebuilds the summary and checks the four films. Repeat the instrumented replays into a new directory with the second command below.

```sh
"$py" -m discovery.estimates --root "$work/pilot" --repeat
"$py" -m discovery.remeasure --root "$work/pilot" --out "$work/new-kit-measurements"
```

In [the comparison table](movies/remeasure/cases.csv) `first_target` counts commands from one. Inside [the clip records](movies/remeasure/kits.json) a call is `[zero-based action, piece pose available, target available]`. Blank entries in the comparison indicate an unverified stream or a missing measurement. Layout 117 shows a successful transition after two estimates lacking a target. Both programs received a target on action 3. Layout 96 shows two original worker exits. The 155 common actions matched between policies. No corresponding line or call traces were accepted for those two trials.

## Look inside one experiment

Experiment names combine task, branch and turn. For example, `peg-prefix-02.0` is version zero of the second independent peg proposal. A family can have versions `.0`, `.1` and `.2`. A rejected family has none. Test labels are the selection pools `initial`, `prefix`, `local`, `transfer`, `local_v0` and `transfer_v0`. Layout indices start at zero and follow the order in `registration.json`. A layout index applies within one task and panel. The two training stages share the same six starts.

```sh
"$py" -m discovery.replay peg peg-prefix-02.0 --stage prefix --index 0 \
  --root "$work/pilot" --timeline "$work/training.json"
"$py" -m discovery.replay peg transfer --root "$work/pilot" --index 0 \
  --timeline "$work/test.json"
```

The timeline aligns each command with the hand state just before it. Positions and full finger opening are in millimetres. Entry zero is the reset. The last state has no next command. Accepted model readings, when present, begin with a numeric tag. Its meaning is a claim in the model's `SIGNALS` comment. Simulator milestones are private analysis fields. The model saw only selected training observations. Inspect the exact prompt in `requests/NAME/request.json` inside the restored data or in the offline viewer.

With Vulkan and EGL available, add `--simulate` for a new physics replay or `--video` for a new recording. Replay feeds the original commands, checks the matched initial observation, all state hashes, milestones and termination, and never executes model code. A recorded worker error has no final command to replay. The recorded prefix must reproduce exactly.

```sh
"$py" -m discovery.replay peg transfer --root "$work/pilot" --index 0 \
  --video "$work/peg.mp4"
```

For matched starts the simulator state and all depth, calibration and joint values must agree. The renderer can change at most eight RGB channels by one intensity level each at reset. Each controller receives the original stored public frame. There is no tolerance for a different physics state.

For the [D2 stability check](ASSEMBLY_CHECK.md), `--verify` recounts the saved measurements and verifies which trials were used. To reproduce them in MuJoCo, use `"$py" -m discovery.settling --root "$work/pilot" --repeat --workers 2`. Every replay ends at the original native success before the separate one-second continuation with robot contact disabled. In `results/settling.csv` each letter in `checks` represents 50 ms. `S` indicates the native geometry still holds and `M` indicates a miss. The original task score remains fixed.

## Check the observations lost during training

The [follow-up protocol](TRACE_CHECK.md) was written after the pilot and before the additional measurement. It uses exactly the 144 training trials sampled in the camera audit. `visibility.json` contains the inclusion decisions, grouped counts and bounded report per usable case. `evidence/signals.json.xz` stores the replay streams. Both reviews are separate from collecting or evaluating a new policy. The `--verify` command compares the stored final values to the original diagnostic stream, binds every site to the source and checks all independently measured camera calls when available.

The command below performs fresh measurements in an isolated worker, reproducing the physical trial and comparing all returned commands. An extra packet may consume CPU time. Allow for differences in availability at the runtime limit. Repeat measurements are written only in the working directory. They leave the published observations unchanged.

```sh
"$py" -m discovery.visibility --root "$work/pilot" --work "$work/signals" --workers 2
```

Each stream entry packs the source line returning the action, the observed camera mask, the number of trace calls capped at 127 and up to four trace packets. Each packet has the source line or zero, a tag and six zero-padded numbers. `instruments.calls` decodes the base-three mask in the order of `movies.APIS`. Digits 0, 1 and 2 mean no completed call, a non-null result and a null result. The last completed call per function per step determines its digit. This measures calls to public helpers. It can miss direct image reads and cannot establish the meaning of the recorded values.

The analysis accepts 116 of 144 nonempty replays. In all 115 where both camera instruments matched, they also agreed on the call steps and whether the function returned a value. A write vanished for an entire tag in 115 of the 116 usable runs. These are separate counts. There were 245 such missing episode and tag pairs among 716 captured pairs. At most four values per step were saved, giving 72,926 captured entries and 43,036 confirmed overwrites in `visibility.json`. The separate per-step count in `evidence/signals.json.xz` peaked at seven, well below its cap of 127. Summing that count gives 85,014 writes. Summing its excess over one gives 55,124 overwrites. These last two totals and the check on the 79 unclipped runs are additional descriptive checks in `discovery.paper`. The [illustration](plots/measurements.png) shows what happened before and after the short-summary selection.

## Are ToolHang failures consistent with the CPU ceiling?

We added this diagnostic after seeing repeated worker exits during training. It uses all six versions from common proposals three and four on their first training layout. Four originally lost their worker and two reached the horizon. The original logs contain elapsed time spent waiting on the worker, including communication. They cannot identify why a process stopped.

After the test, we send the public observations from each replay to the unchanged program in a new isolated worker. The simulator follows the recorded actions only. We compare every reply up to the original length or the first discrepancy. For a lost worker, also send the frame on which it stopped if all earlier replies matched. Never execute another command. The ceiling remains ten CPU seconds. A process can now stop on an earlier frame or produce an additional reply. CPU speed, scheduling and rendering can vary.

`runtime.json` records the consecutive matching replies, the Bubblewrap return code, elapsed call time and a first attempt at estimating resource use. Linux `RUSAGE_CHILDREN` in this process only captured the short-lived work of the direct launcher. Its `child_cpu_s` values near 0.002 seconds are unsuitable for diagnosing the inner interpreter.

`worker_time.json` is a second pass. Before sending any model source, the host opens the Linux CPU counters for the Python worker it started. It samples user plus system ticks after startup and each valid reply. Divide the last entry in `ticks` by `ticks_per_s` for the cumulative worker time before exit, including startup. All four exits occurred after 9.95–10.00 seconds of CPU use in this replay. The completed versions used 1.18 and 1.32 seconds. These timings concern the replay. An exit at the ceiling supports a possible cause of the original failure. Run `"$py" -m discovery.runtime --root "$work/pilot" --sample-cpu --repeat` to take new measurements without overwriting the first two passes.

## What the video panels compare

The test panel follows the [published selection rule](PROTOCOL.md). Filming both arms on a given test start uses one replay if their selected programs are identical. The viewer can jump to the first occurrence of an event. The hand coordinates and full opening under each video are measured on every frame.

The second panel shows **illustrative training revisions**. It compares a new version with its actual training leader. We added these examples after inspecting the common peg and kit trials. For peg we chose the first training layout for `peg-prefix-02.0` and `peg-prefix-03.0` to show the lift counter. Elsewhere we use the first gain in native success in request, version and layout order. If absent we look for a new lift of the first object, then a repaired execution fault, then any change to the command stream. Both programs must have executed at least one command. These examples are intentionally selected for a visible difference. They measure no rates and do not enter the test comparison.

The third panel appears for kits only. After inspecting the test data we took all 128 matched starts of the two tested versions of `kits-local-10`. We filmed both versions where either began a second sequence of negative gripper commands after an intervening non-negative command. The first such command of each sequence is recorded as a zero-based action index in `close_at`. The viewer labels actions starting at one. Both variants contain a retry, so this comparison cannot estimate a benefit from enabling retries. The recordings establish whether the retry ran.

To re-film all examples, use a fresh output directory and one process per task. The simulator uses recorded actions. A second isolated copy of the policy measures calls to perception functions and must agree on every executed command.

```sh
for task in peg kits assembly hang
do
  "$py" -m discovery.movies --root "$work/pilot" --task "$task" --out "$work/movies"
  "$py" -m discovery.movies --root "$work/pilot" --task "$task" --out "$work/movies" --revisions
done
"$py" -m discovery.movies --root "$work/pilot" --out "$work/movies" --retries
```

## Run a selected controller on other scenes

This executes model code. Keep the [isolated evaluator](../../docs/DEVELOPMENT.md#worker-boundary) enabled. Do not import a downloaded policy or run it as a Python script. Export checks the content hash against the version that entered the worker.

```sh
"$py" -m discovery.export peg --choice transfer --out "$work/controller.py"
"$py" -m evaluator run --candidate "$work/controller.py" --tasks PegInsertionSide-v1 \
  --seeds 20 37 --output "$work/new-scenes" --video
"$py" -m evaluator replay "$work/new-scenes"
```

Replace `--choice transfer` with `--version peg-prefix-02.0` to run that earlier version. Other keys are `kits`, `assembly` and `hang`. Match the task ID printed by the exporter. Use new paths for every output.

## Trace a result to the evidence

The test has 3,072 scoring positions, six pools of 128 layouts on each task. The first two proposals for assembly and hanging produced no executable controller. Those two empty pools contribute 256 zeros. Their rows in `trials.csv` have `unavailable=True`, no program or record and the placeholder outcome `interrupted` from the original decision ledger. They did not occupy a worker. For these two pools `scores.csv` keeps the missing assignments in the protocol's fault count and leaves the interval blank. The same 256 entries appear in the separate `unavailable` column of `cost.csv`. Its `assigned` column counts only assignments to actual policies. Of 2,816 such test assignments, 640 shared a program and layout, leaving 2,176 distinct test episodes. No launched episode was interrupted.

| Question | File under `discovery/` |
|---|---|
| What was fixed before generation? | `registration.json` with code, prompts, schedule, layouts and machine, plus `PROTOCOL.md` |
| What did DeepSeek receive and return? | `results/journal.json` contains requests, replies and all stage decisions. `results/programs.csv` is a shorter index. |
| Did the search improve? | `results/learning.csv` includes allocated slots, assigned trials and best scores. Validation columns were calculated after generation. |
| How did each policy score? | `results/trials.csv` gives assignment, version, layout, outcome, action digest and private milestones. Several pools can share one physical test. |
| Did access to other tasks help? | `results/effects.csv` gives paired gains, losses and intervals. `results/scores.csv` gives the selected versions and individual intervals. |
| Did the proposed variants or reported transfer affect behavior? | `results/variants.csv`, `results/reuse.csv`, `readings.json` and `movies/` |
| Which details reached another turn? | `results/feedback.csv` lists the recipient requests for each of the 864 training assignments. |
| Which measurements survived? | `results/signals.csv` associates constant numeric tags with direct `trace` calls and counts the tags present in verified data. |
| Where did motion stop? | `results/events.csv` counts events reached at least once. A transient event can disappear by the end. |
| Did the parts remain in place? | `settling.json` and `results/settling.csv` cover every distinct assembly success across all stages. |
| Did two failures behave differently? | `results/progress.csv` compares proposed versions with their training leaders on matched layouts under the [secondary diagnostic](BLIND_SPOTS.md). |
| How much did the pilot cost? | `results/cost.csv` distinguishes requests, tokens, assignments, distinct executions, commands and timing. |
| Did all action sequences reproduce? | `physics.json` gives coverage by stage and task including fault prefixes. |
| Did the model overwrite its own measurements? | `visibility.json` contains the post-test audit. |
| Did the executable produce the same commands? | `closed_loop.json` covers fresh controller execution. |
| Which reference was run? | `reference.json` and `evidence/reference.json.xz` hold a separate post-test comparison for peg insertion. |

In `trials.csv` each row is an assignment. Count unique non-empty `record` values for distinct physical runs. A missing selection has no record. `episode_seconds` measures wall time inside the rollout, including reset, worker communication and any in-loop instrumentation. `policy_seconds` measures calls to the authoritative worker and `probe_seconds` measures the auxiliary worker. These times overlap the rollout. These are elapsed times. They cannot be added to compute CPU usage. The simulator logs a `worker_error` class for a failed call and sometimes an `exception` type and `source_line` in the original model program. An exit without an exception report does not identify a cause. Empty cells indicate unavailable or inapplicable measurements.

The post-test feedback audit reads the archived DeepSeek messages. It verifies the code and public reports against the exact logged prompts. In `feedback.csv`, `own` and `peer` list recipient IDs in the same and other tasks respectively. A matrix entry conveys the outcome on that particular layout. The corresponding `_details` columns count only explicitly included `layout_to_trials_V` entries. Each contains the original public record for that variant, including any available hand and logger samples. A record is counted once per recipient even when the outcome appears several times. A detailed record can still have no verified logger samples. Recipients are requests, so six exposures of the same win count as one distinct successful trial. A later model can refer to an earlier experiment indirectly. This analysis checks direct exposure only.

The tag analysis was added after observing a model misread its peg telemetry. `trace_counts` gives retained steps per numeric tag on each matched training episode. `signals.csv` groups these counts by family and tag. `kept_steps` refers to the last write on each step. `sampled_steps` counts readings retained in the short summaries for **all** matched episodes, even summaries absent from the next prompt. Multiple writes, conditional execution and failed shadow measurements can each remove a signal. A source line identifies a possible call site only. Dynamic tags and aliases can defeat static attribution. The exact model input is in `journal.json`.

## Publication and new studies

The pilot uses `runs/deepseek-discovery-01` for live collection. Code and prompts were frozen at `fb2fc10`, followed by registration `4f813bb`. Git commits separate the shared beginning (`prefix`), independent continuations (`fork`), final choice (`validation`) and held-out assessment (`test`). Only the first two stages can call the provider. Each request slot has a durable reservation. A missing reply consumes that slot. Interruptions and rejected source remain visible. A sealed stage cannot be opened for collection again.

The diagnostic plan followed the first two replies and preceded physical trials. The unchanged engineering reference, camera instrumentation and selected replays were reserved for after assessment. None can alter the selection. The original 96.8% peg reference remains attached to its own 2,048 layouts.

To rebuild the figures and paper, install Tectonic and provide the [ICML 2025 style archive](https://media.icml.cc/Conferences/ICML2025/Styles/icml2025.zip). Use `--only-cached` if the required TeX packages are already cached. The byte comparison assumes the same Tectonic version, cache, fonts and locked Python environment.

```sh
"$py" -m discovery.paper --style /path/to/icml2025.zip --check
"$py" -m pytest -q tests/test_discovery*.py
python3 scripts/sync_docs.py --check
```

An independent generation run requires a new allocation and its own experiment name. See [the lab guide](LAB_RU.md) for a free preview and the explicit paid-run option. A repeat with the same model name may produce different source. Record the generated programs and compare separate searches at fixed budgets.
