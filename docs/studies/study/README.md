# Running the registered autonomous study

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

**Step 9, 14 December 2026.** The [protocol](../../PROTOCOL.md#step-9-preregistration) fixes an exploratory comparison. The main search, validation and test panels were untouched at registration. [Why these sample sizes?](POWER.md) · [Planning rule](PLANNING.md) · [Deviations](DEVIATIONS.md) · [Report, Appendix H](../report/development.pdf)

The primary question is whether adding clearance guidance to phase-only evolution improves native test success. A second question is whether evolution beats asking DeepSeek for the same number of fresh programs. Five methods share three new proposals per task and repetition. Each method spends seven more slots. Compare the selected programs on new layouts. No controller is supplied by hand.

## Check the registration

Run commands at the repository root with the [locked installation](../../DEVELOPMENT.md#install). Neither a GPU nor a DeepSeek key is required for these checks.

```bash
uv run --locked python -m study plan
uv run --locked python -m study plan --full
uv run --locked python -m study verify --history
uv run --locked python -m study.power
uv run --locked python -m pytest -q tests/test_study*.py
```

- `plan` prints the allocation and maximum costs. Add `--full` to see every task, search seed, method order, panel, checkpoint and random control probability. This only reads scene identifiers.
- `study/registration.json` carries the dated design, sources, hardware, simulator settings, founder prompt fingerprints, model parameters and analysis choices. Its `code_revision` is the parent of the commit that first added the registration. The [registration code](../../../studies/study/register.py) generates that file once after the implementation commit. Keep the original file. Run `git log -1 --diff-filter=A -- study/registration.json` to identify the registration commit.
- `verify` rebuilds the design and compares hashes, prompts and reproducible scene assignments. Add `--history` in a full Git checkout to check the planning and implementation commits and the initial registration. Add `--runtime` on the collection machine to check the machine, driver, Python packages and clean working tree. Actual simulation also checks the task metadata and assets. These checks detect inconsistencies in saved data. They cannot establish provider randomness, server versions behind an unchanged name or an independent timestamp.
- `study.power` reconstructs the [development inputs](../../../studies/study/pilots.py), timing estimates and all 60 simulation cells. It compares the regenerated files with [planning/](../../../studies/study/planning/). Use `--output runs/planning-copy` to save a new copy. No task is reset.
- The tests use synthetic paired outcomes, temporary Git histories and fake provider and simulator responses. They exercise the collection gates and scoring of interruptions. The [full allocation test](../../../tests/test_study_budget.py) rejects every proposal, resumes halfway through and checks that all 71,500 assignments remain in the denominator.

## Rehearse on development scenes

This software check runs all five methods on each registered task using **only archived replies and development seeds**. It needs the GPU, Bubblewrap and simulator setup. No token is read. The [fixture bank](../../../studies/study/rehearsal.py) chooses examples by task, slot and requested function from the [Step 7 and 8 archives](../../../studies/experiments/results/discovery/). The responses were generated for earlier prompts. Rejection, duplicate code and identical trajectories are possible. The results cannot measure method performance.

```bash
uv run --locked python -m study rehearse runs/step9 --stop-after 2
uv run --locked python -m study rehearse runs/step9
uv run --locked python -m study audit --rehearsal runs/step9
uv run --locked python -m study analyze runs/step9-report --rehearsal runs/step9
uv run --locked python -m study replay --rehearsal runs/step9 \
  --job PegInsertionSide-v1/1116/phase --scene 21 --video runs/check.mp4
uv run --locked python -m study replay --rehearsal runs/step9 --all
```

The first command pauses after the second proposal. The second resumes through search, selection and scoring. Repeating it on a completed directory verifies the seals. This small design has one group per task, five slots per method, two checkpoints and 265 assignments across the three stages. The rehearsal keeps its selection inside its own directory. Each figure is labeled as a software check. On the registration machine, 159 search, 60 validation and 30 test episodes ran. Invalid and duplicate proposals accounted for the other 16 search assignments. A complete replay checks 94,507 actions and 94,756 state hashes. These are engineering checks on reused layouts. Any token counts in the rehearsal come from the original replies and can differ from what a new request would cost.

## Collect the main study

**Step 10 only.** This section contacts the paid provider and uses the reserved panels. The [development manager](../experiments/README.md) cannot run this study. Use a single full checkout with the registered hardware, original `uv.lock`, clean Git state and a local `.env` containing `DEEPSEEK_API_KEY` as in the [example](../../../.env.example). The API key stays in the client process. Never put it in a command, transcript, program or Git commit.

The main location is fixed at `runs/autonomous-v1`. Keep a recoverable copy of this ignored directory throughout the study. A fresh clone lacks these local records. Never treat another clone as permission to repeat a billed search or score a new cohort.

| Stage | Fixed assignments | What can affect later work |
|---|---:|---|
| Search | 325 searches × 10 slots × 8 scenes = 26,000 | Public search feedback and native success guide parent selection and mutations. |
| Validation | 325 × 2 checkpoints × 20 scenes = 13,000 | Native wins select one of the two frozen leaders. Prefer the later available checkpoint on ties. |
| Test | 325 selections × 100 scenes = 32,500 | Scoring and reporting only. Empty selections remain in the denominator. |

Allow at most **2,470 distinct provider calls**, with at most 4,096 completion tokens and a 65,536-byte request per call. [Projected serial time](POWER.md#compute-and-depth) is about 51 hours plus verification, replay and reporting. Actual timing and usage can differ. The provider may charge for a lost reply. The limits govern work, without guaranteeing a price.

### Search and validate

```bash
uv run --locked python -m study verify --history --runtime
uv run --locked python -m study search --live
uv run --locked python -m study audit --stage search
uv run --locked python -m study validate
uv run --locked python -m study audit --stage validation
```

Only `search --live` can make requests. With `--stop-after N` it pauses at an **absolute** attributed proposal count, including shared and rejected slots, in the fixed run order. Resume with the same command without the stop option. Finish the full search before validation. Only the eight search scenes enter the [proposal generator](../../../studies/study/searches.py).

### Commit every selection before testing

Verification of the validation stage leaves the decisions unchanged. Validation writes a selection receipt in the run directory and an identical `study/selection.json` for Git. Check the stage digests and the 325 entries, including any nulls, and commit this file before testing.

```bash
git add -- study/selection.json
git commit -m "Freeze all 325 selections before held-out evaluation"
uv run --locked python -m study test
uv run --locked python -m study audit
```

Testing checks the initial Git publication against both the local receipt and reconstructed choices. It binds that commit into the final journal. Only an unattempted assignment can start a new scored episode. Reopening a sealed test verifies the records without rerunning the programs.

### Analyze and replay

```bash
uv run --locked python -m study analyze runs/main-report
uv run --locked python -m study replay --all
```

Use a **new output directory** for each analysis. For a single test video, use `replay --job TASK/SEED/METHOD --scene ID --video runs/case.mp4` using a job and scene from `summary.json` under `examples`, following the [registered example selection](../../PROTOCOL.md#evidence-to-release). The [replay](../../../studies/study/replay.py) runs each specified program in isolation and compares its actions, states, outcome, reset inputs and diagnostics to the stored record. It excludes elapsed times and allowable raw camera rounding. Verification never grants additional credit.

## Reading the evidence

Inside the run directory, `manifest.json` identifies the schedule, registration, source revision and machine. A job name is `TASK/SEED/METHOD`. The [stage controller](../../../studies/study/workflow.py) reconstructs earlier stages in read-only mode before entering a later stage.

| File under the run directory | Evidence |
|---|---|
| `search/JOB/slots/NNNN/` | Request, response, decision, accepted program and completed episode records. Inspect generated source as data only. |
| `validation/JOB/CHECKPOINT/` | Scored episodes for the search leader at that checkpoint. |
| `selection.json` | All selected program identifiers, slots, checkpoint numbers and digests of the sealed search and validation. |
| `test/JOB/` | Individual held-out records and the final panel summary. |
| `STAGE/TASK/starts/` | Checked public reset frames shared across methods and repetitions. |
| `STAGE/cursor.json`, `timing.json` and `seal.json` | Ordered hash chain, outstanding attempt if any, measured time and stage summary digest. |

The [analysis export](../../../studies/study/tables.py) writes these files outside the journals.

| Output | How to read it |
|---|---|
| `proposals.csv` | One row per charged proposal with request hash and size, response origin, parent, permission, status, tokens and recovered or lost successes. A retry retains the anchor and permission. Only fresh mutations count as new decisions. |
| `searches.csv` | One row per method and repetition, with the selected source hash, test wins, assigned denominator, validation area and costs. |
| `curves.csv` | Every checkpoint, including raw validation success, running best, charged and recorded search episodes and known cumulative tokens. |
| `panels.csv` | Every validation and test assignment including empty and interrupted trials. Private milestones are for analysis only. |
| `summary.json` | Stage totals, costs, method summaries, distinct eligible parents, paired estimates and the first executed success and failure for B, C and E on each task. Rates are fractions. Effects and intervals ending in `_pp` use percentage points. Undefined conditional rates appear as `null`. |
| `curves.svg` and `paired.svg` | Mean validation progress against budget, executions and known tokens, and paired test differences with nominal intervals for the equal-weight mean and each task. |

## Recovery and exclusions

The [journal](../../../studies/study/ledger.py) binds each attempt to its input before issuing it. Stop at a slot boundary where possible. After a process interruption, fix the cause and repeat the same stage in the same directory. The runner verifies the completed prefix and uses any durable reply or episode. A reserved attempt with no record is charged as lost. No request or scored trial gets a free retry. An interrupted timer carries a partial-time flag. A missing completed file, inconsistent journal or provider mismatch stops the study. Preserve the records and restore an intact backup if possible.

A static rejection or duplicate spends its slot. An interrupted search batch cannot enter the archive. A lost validation or test assignment scores zero. An unavailable checkpoint has no valid selection. The [protocol](../../PROTOCOL.md#failures-and-stopping) specifies all denominators and stop conditions. Record incidents and any changes in the [deviation log](DEVIATIONS.md) with the observations already seen. Do not edit the registered files or silently substitute another environment, model, schedule or subset.
