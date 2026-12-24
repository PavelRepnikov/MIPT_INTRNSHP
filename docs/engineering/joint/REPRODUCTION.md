# Verify the peg searches or try a new one

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

[Joint search plan](PLAN.md) · [Camera choice plan](route/PLAN.md) · [Opening repair plan](aperture/PLAN.md) · [Timing plan](pace/PLAN.md) · [Pickup follow-up](grip/REPRODUCTION.md) · [Project setup](../../DEVELOPMENT.md#install)

Run these commands from the **repository root**, including when reading the copy under `docs/`. The commands below need no DeepSeek key. The only commands that can send a model request are the two historical collection stages with an explicit `--live` flag. Neither can overwrite the sealed study.

## Recount the results with standard Python

```sh
python3 -I -S joint/check.py --route --aperture --pace
python3 -I -S joint/check.py --route --aperture --pace --raw
```

The first command checks source digests, the order of the receipts, search budgets, rankings and paired results. It walks the fitted camera rules, recounts the choices on the validation folds and checks the opening repair against its two parents and two controls. It also recreates the 24 development pairs (48 layouts) and checks both timing choices on their independent panel. Omit `--route`, `--aperture` or `--pace` to skip the corresponding study.

The second command reads the compressed journals without extracting or executing any robot code. It checks every action and reset fingerprint and recounts insertion from the observed tip coordinates. It compares the camera program with the chosen strategy run separately. For the opening repair, it checks whether the actions, states and outcomes of each parent were preserved when the parent already had a target.

Including both `--aperture` and `--pace` checks the [first-image comparison](aperture/schedule/PLAN.md) on both test panels. With `--raw` the checker matches the reset frames, commands and physical states through pickup against the earlier tests.

The [pickup reproduction guide](grip/REPRODUCTION.md) adds `--grip` to both commands. It covers the separate 2,048-layout study and the comparisons restoring one pickup setting at a time.

The [independent checker](../../../engineering/joint/check.py) trusts the committed evidence as its input. It cannot prove how the trajectories were obtained. The full audit below also reconstructs the search algorithm, verifies Git ancestry and checks the exact camera measurements used by the selector.

## Read on another device

The [review ZIP](REVIEW.txt) includes the offline viewer, clips, paper, tables, exported programs and all files required by the first check. Extract it before opening `joint/index.html`. The optional larger edition adds the original journals for the second check. Both checks work with the Python standard library alone.

To *build* either edition from a full checkout, use the [environment below](#set-up-the-locked-python-environment) and choose a new destination. The builder reads the committed files, checks the viewer and receipts, verifies the ZIP contents and prints the file digest.

```sh
uv run --locked --offline python -m joint.release --out runs/peg-joint-review.zip
uv run --locked --offline python -m joint.release --raw --out runs/peg-joint-evidence.zip
```

## Set up the locked Python environment

Install the dependencies once with `uv sync --locked --python 3.12`. Use a full checkout with Git history for the publication checks. Keep these shell settings for all subsequent examples.

```sh
unset DEEPSEEK_API_KEY DISPLAY WAYLAND_DISPLAY
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
work=$(mktemp -d)
uv run --locked --offline python -m joint verify
uv run --locked --offline python -m joint.route verify
uv run --locked --offline python -m joint.aperture verify
uv run --locked --offline python -m joint.pace verify
uv run --locked --offline python -m pytest -q tests/test_joint*.py
```

The last command runs the unit tests. Simulator tests are a separate step. The [main registration](../../../engineering/joint/registration.json) records the package versions, machine, controller identities, random streams and excluded panels. The [selector design](../../../engineering/joint/route/design.py) binds its ten controllers to the earlier confirmation result. The [opening repair design](../../../engineering/joint/aperture/design.py) fixes the two parent programs and the split of the 41 development layouts that lacked a target.

## Restore and reconstruct all four searches

```sh
uv run --locked --offline python -m joint.evidence verify
uv run --locked --offline python -m joint.evidence --route verify
uv run --locked --offline python -m joint.evidence --aperture verify
uv run --locked --offline python -m joint.evidence --pace verify
uv run --locked --offline python -m joint.evidence --once verify
uv run --locked --offline python -m joint.evidence restore "$work/main"
uv run --locked --offline python -m joint.evidence --route restore "$work/selector"
uv run --locked --offline python -m joint.evidence --aperture restore "$work/repair"
uv run --locked --offline python -m joint.evidence --pace restore "$work/timing"
uv run --locked --offline python -m joint.evidence --once restore "$work/first"
uv run --locked --offline python -m joint audit --root "$work/main"
uv run --locked --offline python -m joint.route audit --root "$work/selector" --primary "$work/main"
uv run --locked --offline python -m joint.aperture audit --root "$work/repair" --primary "$work/main"
uv run --locked --offline python -m joint.pace audit --root "$work/timing" --calibration "$work/selector"
uv run --locked --offline python -m joint.aperture.once audit \
    --root "$work/first" --opening "$work/repair" --timing "$work/timing"
```

Restoration requires fresh destination directories. Each part has a byte count and hash. The reader checks the file names, sizes, content digests and complete experiment before publishing the directory. For an existing restoration, use `verify --against "$work/main"` or `--route verify --against "$work/selector"` instead of restoring over it.

The [runner](../../../engineering/joint/runner.py) rebuilds the prompts, parses the recorded replies, compiles each program and reconstructs every change, cache hit and ranking. It also recomputes the paired intervals. The [camera audit](../../../engineering/joint/route/run.py) remeasures the public starting frames and refits the tree. The [opening audit](../../../engineering/joint/aperture/run.py) reruns the original target checks, rebuilds the choice of estimator and compares the two repaired programs with their parents. Passing `--primary` checks that each of the 512 original test starts was reused byte for byte.

The [timing audit](../../../engineering/joint/pace/run.py) matches the 48 reused attempts against the calibration journal. It then verifies the 192 validation and 1,024 independent test starts. The standard library checker recounts the wins and losses grouped by estimated tip offset. With `--raw` it matches each replay to its complete recorded episode and compares the first 81 commands and the corresponding physical states with those of the unchanged parent. Reconstructing the offsets from live sensor readings requires the simulator.

The [image schedule audit](../../../engineering/joint/aperture/once.py) finds every eligible reset from the two original sets of sensor frames. It verifies the first-image target, both source identities, all new trials, any differences through command 46 and the conditional paired comparisons. Only the single-image program required extra simulations.

For a source export without the Git graph, skip the four `verify` commands that check publication history. Add `--no-history` to all five `audit` commands and to `joint.export`. File and trajectory checks still apply. The inspection commands leave the recorded outcomes untouched.

## Follow one complete search

The following example regenerates all three validation winners from group 1 using only its saved screening and validation records.

```sh
uv run --locked --offline python -m joint.repeat replay \
    --root "$work/main" --group 1 --out "$work/group-1"
```

This produces `joint.py`, `staged.py` and `blind.py`. Choose any group from 1 through 10. The three files correspond to the same search budget. The main deployment choice also had extra refinement.

## Export and execute the chosen controllers

Exporting from the committed choices requires the repository history. You can also copy the saved programs under `joint/results/`, `joint/route/results/`, `joint/aperture/results/` and `joint/pace/results/`. Keep their bytes intact. Use the evaluator sandbox to run them.

```sh
uv run --locked --offline python -m joint deploy --out "$work/selected.py"
uv run --locked --offline python -m joint.route deploy --out "$work/camera.py"
uv run --locked --offline python -m joint.aperture deploy --out "$work/repaired.py"
uv run --locked --offline python -m joint.aperture deploy --parent incumbent --out "$work/transfer.py"
uv run --locked --offline python -m joint.pace deploy --out "$work/preferred.py"
uv run --locked --offline python -m joint.pace deploy --program learned --out "$work/learned.py"
cmp "$work/selected.py" joint/results/controller.py.txt
cmp "$work/camera.py" joint/route/results/adaptive.py.txt
cmp "$work/repaired.py" joint/aperture/results/selected.py.txt
cmp "$work/transfer.py" joint/aperture/results/incumbent.py.txt
cmp "$work/preferred.py" joint/pace/results/preferred.py.txt
cmp "$work/learned.py" joint/pace/results/learned.py.txt
```

`preferred.py` is the strongest of the controls and generated programs on timing validation. `learned.py` is the strongest generated timing strategy on that panel. The files will be identical if the generated program won overall.

The remaining simulation examples require the [GPU and sandbox setup](../../DEVELOPMENT.md#local-evaluator-check). Layouts 20 and 37 are old development examples. These checks do not contribute to any test score.

```sh
uv run --locked --offline python -m pytest -q -m sim tests/test_joint*.py
uv run --locked --offline python -m evaluator run \
    --tasks PegInsertionSide-v1 --seeds 20 37 --candidate "$work/selected.py" \
    --output "$work/selected-run" --video
uv run --locked --offline python -m evaluator replay "$work/selected-run"
uv run --locked --offline python -m evaluator run \
    --tasks PegInsertionSide-v1 --seeds 20 37 --candidate "$work/camera.py" \
    --output "$work/camera-run" --video
uv run --locked --offline python -m evaluator replay "$work/camera-run"
uv run --locked --offline python -m evaluator run \
    --tasks PegInsertionSide-v1 --seeds 20 37 --candidate "$work/repaired.py" \
    --output "$work/repaired-run" --video
uv run --locked --offline python -m evaluator replay "$work/repaired-run"
```

Compare the original and repaired challenger on the original machine. On layout 20 both programs completed the insertion on command 94. Every command and physical state matched. On layout 37 the original picked up the peg but had no target and ran out of time. The repair changed the first transport command at 47, entered the opening at 86 and completed the insertion at 94. The [simulator regression test](../../../tests/test_joint_aperture_report.py) checks this example with matched reset frames. The preferred timing program also succeeded at command 94 on both examples. To run it, change the candidate to `"$work/preferred.py"` and choose a new output directory.

## Start an independent search on new layouts

The [repeat command](../../../engineering/joint/repeat.py) needs the registered model proposals and a simulator. It does not need the raw archives. It reuses the requested group's three DeepSeek strategies, draws a new numerical comparison and explores all three methods on the same 16 screening and 32 validation layouts. A run costs **1,200 assigned simulator attempts** and zero new API calls. The seed also controls the new numerical mutations. It excludes panels registered through the timing study. We ran the example below and [recorded its 48 layouts](../../../engineering/joint/grip/rehearsal.json) for exclusion from the subsequent pickup study. If running it with a different seed, check for overlap with later studies before treating any layouts as fresh.

```sh
uv run --locked --offline python -m joint.repeat run \
    --group 1 --seed 889102 --workers 2 --out "$work/independent"
uv run --locked --offline python -m joint.repeat audit "$work/independent"
```

The output directory holds the input identity, reset frames, actions, outcomes, decisions and three executable winners under `programs/`. Repeat the same command after an interruption. Only attempts with no recorded outcome can be repeated. Choose a different directory for a different group or seed. Validation wins are selection scores. Use another untouched panel to measure generalization.

## Regenerate the tables, replays and report

```sh
uv run --locked --offline python -m joint.export --root "$work/main" --verify
uv run --locked --offline python -m joint.route.publish --verify
uv run --locked --offline python -m joint.aperture.publish \
    --root "$work/repair" --primary "$work/main" --verify
uv run --locked --offline python -m joint.pace.publish --root "$work/timing" --verify
uv run --locked --offline python -m joint.movies --root "$work/main" \
    --aperture-root "$work/repair" --pace-root "$work/timing" --verify
uv run --locked --offline python -m joint.view --verify
```

The movie check compares identities, hashes, durations and frame counts. The following additional checks require the simulator. These replays compare the opening measurements with `joint/aperture/rays.json` and reconstruct the predicted tip offset before command 82 on the 48 development cases and all 1,024 timing test layouts. Rendering the clips again verifies every action, physics state, milestone and native outcome. Video encoding can differ across platforms.

```sh
uv run --locked --offline python -m joint.aperture.trace --root "$work/repair" --verify
uv run --locked --offline python -m joint.pace.probe --development --root "$work/selector" --verify
uv run --locked --offline python -m joint.pace.probe --root "$work/timing" --verify
uv run --locked --offline python -m joint.pace.decisions --root "$work/timing" --verify
uv run --locked --offline python -m joint.pace.retention --root "$work/timing" --verify
uv run --locked --offline python -m joint.movies --root "$work/main" \
    --aperture-root "$work/repair" --pace-root "$work/timing" --out "$work/new-videos"
```

The paper uses Tectonic and the ICML 2025 archive pinned by [the project report builder](../../../studies/report/build.py). With a populated Tectonic cache and a local style archive, compare every generated PDF and PNG byte with the release.

```sh
uv run --locked --offline python -m joint.paper --check --only-cached \
    --style /path/to/icml2025.zip
python3 scripts/sync_docs.py --check
```

For a fresh build, omit `--check` and choose new `--out` and `--plots` paths. If the style archive or TeX support files are missing, omitting `--style` or `--only-cached` respectively permits downloading those dependencies.

## Read the records

- `propose.json` holds the 30 original strategy choices and token counts. The corresponding archives contain the requests and limited response fields.
- `search.json` contains every proposal, parent, changed stage, score, validation winner and source identity. Position zero is the common starting point.
- `results/screening.csv` lists the 16 outcomes of every screening position. `first_motion` is the first position in that group and method with exactly the same recorded commands, physical state hashes and endpoints on all 16. `first_pattern` only matches which starts succeeded. Matching on 16 starts cannot establish equivalence elsewhere. In the viewer, choose joint search, group 7, position 5, then expand **Which training layouts changed?** This exploratory analysis uses stored records and has no influence on selection.
- `refine.json` records the eleven-entry pool, four feedback-informed suggestions, numerical variants and confirmation choice. Its slot numbers start at zero.
- `assessment.json` contains the test outcomes and uncertainty estimates for the primary study. A `W` marks an insertion, `-` a normal miss and `E` a program fault. Empty fields for group winners beyond the first 128 layouts in the CSV mean the layout was outside that comparison.
- `results/group_trials.csv` has one row for each of the 30 group winners on each of 128 test starts. The grasp target is the commanded offset computed from the **camera estimate**. The first changed command is relative to that group's joint program. The [group analysis](../../../engineering/joint/finalists.py) aggregates these exploratory measurements in `results/group_mechanics.csv`. Columns beginning with `joint_gains` count wins for the joint program where the named method missed. Last-five contact requires more than one newton at every one of the final five commands.
- The [extra group clips](../../../engineering/joint/movies.py) illustrate the two largest positive and the largest negative differences between joint and one-stage search. Inside each group the example is the first outcome change in that direction. We chose this illustration after seeing the group scores. Switch the trace from distance to peg or camera contact force, then select **First entry** to compare the rest of the push. Contact readings are rounded for display.
- `route/selection.json` and `route/assessment.json` contain the training decisions, fitted cutoffs, shared test choices and trajectory agreement. Library index zero is the prior controller with recovery. It differs from slot zero of the original searches.
- `aperture/selection.json` and `aperture/assessment.json` hold the opening rules, validation rankings, eligible test layouts, fixed comparisons and transfer results. `aperture/rays.json` records each eligible layout. The [camera replay](../../../engineering/joint/aperture/trace.py) checks the selected estimator and visible center control separately, requiring identical commands and physical states through pickup. The viewer shows both final estimates on every frame. The first paired gain against this control occurred on layout 115. The point coordinates are rounded to 0.1 mm for display and the target coordinates to 0.001 mm.
- `pace/selection.json` and `pace/assessment.json` contain 36 screening positions, seven finalists and seven test programs. The test includes earlier references. `pace/development.json` and `pace/observations.json` hold the tip estimates reconstructed from camera and joint observations. The new panel has its own layout numbers starting at one.
- `pace/decisions.json` follows every activation of the chosen timing strategy. The [decision replay](../../../engineering/joint/pace/decisions.py) reconstructs the grip and uses public observations to compute the waiting targets and push. It checks every action from command 82 through termination against the learned program's recording. A fit field of `null` means no fit was requested. A value of `false` means the camera fit failed. The first activation measurement uses the original axis. Subsequent offsets use the corrected axis. These are estimates of where the tip is, so they can be wrong if the peg slips.
- `pace/results/test.csv` also records which milestone the learned program reached, whether each part was pressing against the fixture above one newton for all five final commands, and how many of the seven programs succeeded. The failure clips cover the first shared miss in panel order for each observed category. The missing-target category requires a lift without entry and no estimated target. A missed grasp takes precedence. The `--raw` check recounts the failure groups and contact figures from the archived trajectories.
- `pace/retention.csv` reports the shared pickup at five points before the timing choice. The suffix is the **next** command. `gap_mm` sums the two finger joints and `fit` attempts a wrist fit using the same closure estimate at each point. The simulator supplies `held`, the peg axis for `down_deg` (positive toward the hand's local Z axis), and `tip_z_mm_82` in the opening frame after command 81. Use `layout` and `seed` together to join these diagnostics with `pace/results/test.csv`.
- `cost.csv` in each results directory distinguishes assignments from physical executions. Active time sums collection sessions. Concurrent worker seconds overlap and cannot be added to wall time.
