# Reproduce the rewind experiment

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

[Main findings](README.md) · [Study plan](PLAN.md) · [Verification plan](FORWARD.md) · [Backward target](RETREAT.md) · [Interactive replay](index.html) · [Paper](rewind.pdf)

Run commands from the **repository root**. No step uses a DeepSeek key. The viewer opens directly from a checkout. Keep the `videos/` and `contacts/` directories next to it for playback. The [paired outcomes](results/paired.csv) and [program totals](results/controllers.csv) work in a spreadsheet.

## Recount the experiment with plain Python

The [independent checker](../../../engineering/rewind/check.py) uses the standard library only. It streams the compressed journals without extracting or executing the programs.

```sh
python3 -I -S rewind/check.py --tables --supplements
```

It checks the source bytes and chained records, matches each initial observation and layout, derives the first qualifying warning from public measurements and commands, and rechecks every prefix and unchanged replay. It checks native success against the privately logged peg tip and opening radius. It reconstructs the screen, selection, gains and losses and compares the execution CSVs. The `--supplements` option also checks the two sets of sandbox digests and recounts the zero-shift trials, including signed tip travel. For just the early stages, omit that option and use `--through screen` or `--through search`.

These are consistency checks. They assume the committed evidence is the evidence to review. The next steps also check Git history, regenerate the paired intervals and verify the full publication. Re-executing the programs requires the simulator.

## Reconstruct the registered decisions

Use a full Git checkout and the [pinned environment](../../DEVELOPMENT.md#install). Install dependencies once with `uv sync --locked --python 3.12`. After installation, the commands below work offline. Start in a shell with the following settings.

```sh
unset DEEPSEEK_API_KEY DISPLAY WAYLAND_DISPLAY
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
uv run --locked --offline python -m rewind verify
uv run --locked --offline python -m pytest -q tests/test_rewind*.py
```

The registration binds the [candidate sources](../../../engineering/rewind/programs/), [sampling code](../../../engineering/rewind/design.py), [motion generator](../../../engineering/rewind/motion.py), [trigger and branch runner](../../../engineering/rewind/engine.py), [collector](../../../engineering/rewind/run.py) and [decision rule](../../../engineering/rewind/scoring.py). The [screen receipt](cases.json) precedes the [selected movement](selection.json), which precedes the [unfiltered assessment](assessment.json). Each receipt carries a digest of the previous receipt and an ordered digest of the individual runs.

The [archive reader](../../../engineering/rewind/evidence.py) validates filenames and sizes, hashes the compressed parts and unpacked records, and verifies the reconstructed receipts in a temporary directory. It only restores into a new destination. The commands below use a fresh temporary folder so an existing `runs/` tree can stay in place.

```sh
review=$(mktemp -d)
journal="$review/journal"
uv run --locked --offline python -m rewind.evidence restore "$journal"
uv run --locked --offline python -m rewind.evidence verify --against "$journal"
uv run --locked --offline python -m rewind audit --root "$journal"
uv run --locked --offline python -m rewind.export --root "$journal" --verify
uv run --locked --offline python -m rewind.movies --root "$journal" --verify
uv run --locked --offline python -m rewind.direct audit --root "$journal"
uv run --locked --offline python -m rewind.forward audit --root "$journal"
uv run --locked --offline python -m rewind.retreat audit --root "$journal"
uv run --locked --offline python -m rewind.contacts audit --root "$journal"
uv run --locked --offline python -m rewind.intervals
uv run --locked --offline python -m rewind.view --verify
```

The audit is read-only. For a source export without the full Git graph, use `--no-history` on `rewind audit`, `rewind.export`, `rewind.movies` and the `audit` commands for `rewind.direct`, `rewind.forward`, `rewind.retreat` and `rewind.contacts`. This skips commit ancestry checks. The archived results, source and physical prefixes must still agree. The movie check verifies each digest, ending frame and duration. It does not render new frames.

## Run the chosen movement on a robot program

The remaining simulation examples require the [GPU and sandbox setup](../../DEVELOPMENT.md#local-evaluator-check). The first uses new output locations, the existing evaluator, and no archived initial images. Keep the environment settings above. The program runs from reset in one isolated process per episode. It has no recorded actions or branch labels.

```sh
demo=$(mktemp -d)
uv run --locked --offline python -m rewind.deploy --parent 2 --out "$demo/rescue.py"
uv run --locked --offline python -m evaluator run --tasks PegInsertionSide-v1 \
    --seeds 319086487 334221528 --candidate "$demo/rescue.py" \
    --output "$demo/run" --video
uv run --locked --offline python -m evaluator replay "$demo/run"
```

On the original system, the [first scene](index.html?case=2/319086487&move=22#examples) succeeded at command 60 after a warning at 43. The [second scene](index.html?case=2/334221528&move=22#examples) timed out. Select movement 5 there to see how another setting succeeded in the development search. Keep the compiled program inside the evaluator sandbox. Its first part is generated source.

To repeat the old-layout rehearsals for the replay, compiled program and zero-shift check, run the following command.

```sh
uv run --locked --offline python -m pytest -q -m sim tests/test_rewind*.py
```

## Repeat the development and assessment checks

With the restored `journal` and `review` from above, the following commands recompile the programs, execute them in the sandbox and compare every episode to the matching registered trajectory. The optional [direct check](../../../engineering/rewind/direct.py) covers the entire 40 × 33 development grid. It reruns each original and all 32 alternatives in single uninterrupted episodes. The [forward check](FORWARD.md) covers the selected movement on the 20 × 64 unfiltered assessment. Both are separate verification expenses. Choose fewer workers on a smaller machine.

```sh
uv run --locked --offline python -m rewind.direct collect \
    --root "$journal" --workers 2 --out "$review/direct.json"
uv run --locked --offline python -m rewind.direct audit \
    --root "$journal" --out "$review/direct.json"
uv run --locked --offline python -m rewind.forward collect \
    --root "$journal" --workers 3 --out "$review/repeated.json"
uv run --locked --offline python -m rewind.forward audit \
    --root "$journal" --out "$review/repeated.json"
uv run --locked --offline python -m rewind.movies --root "$journal" --out "$review/films"
```

For both checks, the evaluator reads the same public reset as in the original comparison. The [reset matcher](../../../src/search/resets.py) verifies the full initial physics and allows at most eight RGB channel differences of one unit in the newly rendered frame. It accepts no discrepancy in calibration, depth or joint readings. It then supplies the stored frame. Every subsequent observation comes from the current simulation. The [development](direct.json) and [assessment](forward.json) receipts record per-episode digests and timing. Exact physics reproduction depends on the [registered system](registration.json).

## Isolate the initial backward target

The [supplemental comparison](RETREAT.md) removes one commanded displacement from move 22. The [implementation](../../../engineering/rewind/retreat.py) compiles the changed program for every parent. It runs once on each of the 40 development failures and on every unfiltered assessment start with a warning. A start without a warning needs no new execution. These trials cannot change the original results.

The zero-shift and contact collectors [save individual measurements](../../../engineering/rewind/checkpoint.py). Repeat the identical command to resume an interrupted collection. For a custom output such as `"$review/zero"`, the saved work is next to it in `"$review/zero.work"`. The project defaults use `runs/peg-rewind-v1/checks/`. The input digest covers the method, schedule, previous decisions and, for the zero-shift test, the worker count. An unclosed clock is marked as a lower bound. After publication, choose a new output and work directory for any independent repeat.

The [summary](retreat/summary.json) binds the program digests and the compressed episodes. The [paired rows](retreat/paired.csv) give all 40 + 640 + 640 assignments. A blank trigger leaves the original outcome in both columns. The two `axial_mm` columns give measured displacement along the simulator's opening axis after the warning. Positive means advance. The `ticks` columns give the number of commands measured, up to six.

The audit above reconstructs the comparison from the saved episodes. The following commands rerun the supplemental trials in a new directory and check their prefixes and outcomes.

```sh
uv run --locked --offline python -m rewind.retreat collect \
    --root "$journal" --workers 2 --out "$review/zero"
uv run --locked --offline python -m rewind.retreat audit \
    --root "$journal" --out "$review/zero"
cmp "$review/zero/paired.csv" rewind/retreat/paired.csv
```

The CSV includes `rounded_channels`, which records reset rendering variation even when the matched input and trajectory agree. If that field differs, compare the actual columns before attributing a difference to the robot.

## Replay the fixture contacts

The [contact analysis](CONTACTS.md) is exploratory. We looked at the outcomes before choosing two contrasting programs. The [viewer](index.html#contrast) synchronizes them at the warning on one shared layout. The [recorded signals](contacts/index.json) for the illustration contain the gap to success and a pair of forces after every command, in order from command 1. The first force is between the wrist camera assembly and the fixture. The second is between the peg and the fixture.

The [contact table](contacts/trials.csv) covers every switch to move 22. In `rewind/contacts/forces.json.xz`, one record per row contains all measurements in `samples`. The audit checks the tables, video durations, digests and association to the original episodes. To measure the forces again, use the following commands. Each run verifies the original actions, state hashes and outcome and makes no new policy decisions.

```sh
uv run --locked --offline python -m rewind.contacts collect \
    --root "$journal" --out "$review/contacts"
uv run --locked --offline python -m rewind.contacts audit \
    --root "$journal" --out "$review/contacts"
cmp "$review/contacts/trials.csv" rewind/contacts/trials.csv
```

The [replay code](../../../engineering/rewind/contacts.py) uses the calibrated simulated Panda and the fixed camera link defined in the installed ManiSkill package's `assets/robots/panda/panda_v3.urdf`. Force norms use newtons and projection uses millimeters. The camera and peg signals are sampled at the last physics step of each command. A zero reading cannot exclude an earlier contact.

## Check the exploratory comparison within programs

The [projection check](../../../engineering/rewind/projection.py) joins the contact and backward-target tables on group, program and layout, checks the warning time and selected outcome, and excludes development cases. It uses no forces. Run it with the standard library.

```sh
python3 -I -S rewind/projection.py
```

`all` compares the projection at each successful switch with every miss in that program group. `changed` keeps only warnings where changing the target also changed the outcome. Here the comparison pairs a win unique to move 22 with a win unique to the 0 mm version. `pooled` allows different programs and `same` requires the same program. A tie counts as half. Programs with more win–miss pairs have more weight. A start can belong to many pairs, so the pair counts are not independent sample sizes.

## Build the paper and viewer

Use Tectonic and the ICML 2025 style archive pinned by [the project report builder](../../../studies/report/build.py). With a populated Tectonic cache, the following checks regenerate the paper, PNG figures and interactive comparison without network access.

```sh
uv run --locked --offline python -m rewind.paper --check --only-cached \
    --style /path/to/icml2025.zip
uv run --locked --offline python -m rewind.view --verify
python3 scripts/sync_docs.py --check
```

For a fresh build, omit `--check` and choose new `--out` and `--plots` paths. Omitting `--style` lets the report builder fetch the style archive and verify its pinned checksum. Omit `--only-cached` if Tectonic still needs its typesetting files. The [source](rewind.tex) uses tables generated from the saved evidence.

## Read the data

| File | Unit and use |
|---|---|
| [Program origins](results/sources.csv) | One row per eligible search group drawn, including the reserve. The policy digest identifies exact bytes. |
| [Screen](results/screen.csv) | One original execution per new development layout, in the order each program saw them. |
| [Warnings](results/warnings.json) | Five public actions and six public measurements ending at each selected warning. The frame entries are tool position along the axis, a rigid prediction of tip position and the fitted tip position. Positions are in millimeters in the estimated opening frame. Program and scene identify the record. They are never policy inputs. |
| [Cases](results/cases.csv) | One row per stall, with the space-separated indices of successful movements. |
| [Movements](results/movements.csv) | One row per setting. Distances are target millimeters, angles are degrees and ticks are 50 ms control steps. |
| [Branches](results/search.csv) | One executed trajectory per movement per stall. Move −1 is the unchanged replay. Moves 0 and 1 are references. Moves 2–31 are numerical draws. |
| [Execution list](results/assessment.csv) | Move −2 is the original execution. Only qualifying warnings produce three additional simulator runs. |
| [Pairs](results/paired.csv) | One row per program and new layout, with all four native outcomes. A blank trigger means one unchanged trajectory supplies all four entries. |
| [Summary](results/summary.json) | Counts, costs, selection and paired contrasts. The paired intervals resample layouts with the ten programs per panel fixed. |
| [Early distances](results/distance_checks.csv) | Private measurements at the warning and six commands later. Positive change means farther from success. |
| [Time to improvement](results/patience.csv) | Count the winning numerical attempts and distinct stalls left if a trial must beat its initial gap at least once by a given command. |
| [Search budget](results/opportunities.csv) | Average best single setting and number of recoverable cases over uniformly chosen subsets of the numerical menu. |
| [Leave-one-out](results/leave_one_out.csv) | Omit one development program, choose on the remaining nine, then score the four omitted stalls. |

The last four tables are exploratory. They cannot change the chosen movement. The [compressed gap curves](../../../engineering/rewind/results/distances.json.xz) keep common prefixes once, then store one suffix per movement. Command 1 follows reset. The position at warning command `t` is the last prefix entry. The first suffix entry follows command `t + 1`.
