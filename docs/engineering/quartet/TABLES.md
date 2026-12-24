# How to read the quartet data

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

All tables use the same search identity. **Group** runs from 1 to 12. **Rep** identifies one of 48 pairs of searches. Each pair has three common initial replies and two branches. **Job** identifies a branch by task, search seed and arm. W (`wrist`) edits programs with wrist feedback on placement. E (`fresh`) samples new programs. A slot number refers to one proposal in that branch. Two jobs may have identical source bytes. We retain both observations.

## Audit paths

The [exporter](../../../engineering/quartet/export.py) first audits all three journals. The collector reconstructs the prompts, decisions, execution summaries and seals from the original replies. The [tables](../../../engineering/quartet/tables.py) include a row for every assigned simulator position. The [registered estimator](../../../engineering/quartet/metrics.py) consumes the selected programs and assessment outcomes. It never uses the later exploratory tie check to calculate the primary result.

The portable calculation works from the four decision files and the published `results` directory. It only needs [check.py](../../../engineering/quartet/check.py), [recount.py](../../../engineering/quartet/recount.py), NumPy and SciPy. It checks hashes, recomputes parents, rankings, eligibility and checkpoint choices, and reconstructs the allocations, token charges and statistical estimates. Its input consists of reported observations. Checking them against the replies, trajectories and immutable Git history is a separate, deeper audit.

```sh
uv run --locked python -m quartet.check
```

## What each CSV contains

| File | Unit | Fields to inspect |
|---|---|---|
| `choices.csv` | One row per pair | W and E arrival counts for the three founders, the chosen branch, the other view and an indicator of any difference in their founder summaries. A blank arrival count marks an ineligible founder. |
| `slots.csv` | One proposal | Request and reply hashes, charged usage, eligibility, parent, edited source, phase, measurements, progress, retained leader, selection. |
| `episodes.csv` | One simulator assignment | Stage, seed, physical layout hash, proposal or checkpoint, outcome, steps, milestones, public search measurements and record hashes. |
| `checkpoints.csv` | One checkpoint per job | Search leader at that budget, charged positions, observed trials, search and validation wins and selection. |
| `runs.csv` | One job | Attributed tokens, selected checkpoint and policy, validation score and assessment wins. Score −1 marks no selected program. |
| `assignments.csv` | One branch assignment for a method and group | Four letters in order of increasing rep, ties, winner positions, individual probability, total wins across ties and best available program. |
| `weights.csv` | One branch per method and group | Probability of entering the competition and of winning it. Divide each integer by 144. |
| `groups.csv` | One deployment decision | Chosen branches, edit count, mean success under each method and the paired differences. These 12 rows are the units for the primary interval. |

`summary.json` contains estimates at full precision. `files.json` lists hashes, counts and commit IDs. CSV rows representing different allocation policies reuse the exact same observations. Never add their wins together as independent attempts.

### Search and simulation

* `parent` is the proposal to which the generator responds. `anchor` is the actual program being edited. During a repair these can differ. `allowed` names the single phase if restricted. `changed` lists the phases changed in an accepted parse. `policy` identifies assembled source bytes. `syntax` ignores cosmetic syntax differences. `behavior` hashes the action streams and terminal outcomes used to retain distinct leaders.
* `arrival` and `previous_arrival` use only public search observations. Combine them with logical OR within a start to reproduce the founder rule. Search ranking uses `arrival`, the count carried by the current diagnosis. `entry_tick` is the recorded placement command index, starting at zero. `measurement` is the status of the public comparison. `delta_y_mm` and `delta_z_mm` only exist for measured starts. The trusted evaluator separately records the first `near`, `grasped`, `lifted` and `entered` milestones. A blank means the event was absent or the trial was unavailable.
* `attempts` counts charged simulator attempts. `unattempted` marks a search position that did not start, for example after an invalid reply. `empty` marks a scoring position without a candidate. `interrupted` marks an attempt without a durable result. Only `success` earns a win. Only fully evaluated eligible records can enter the search archive.
* Request usage is attributed to each job, including shared replies. Count only `origin=live` for actual model calls. A missing token count stays unknown. `cost_per_quartet` weights all four entered searches, including those with no chance of deployment. Its `attempts` field covers the search stage only. Each policy also pays for 160 validation positions before choosing one program.

### Deployment and uncertainty

Position numbers 1 to 8 alternate E, W for each pair in ascending rep order, irrespective of execution order. `entered` sums to 576 units per group and method. `deployed` sums to 144. `tiebreak` is populated only for the separate [exploratory analysis](ties/PLAN.md). The weight of a repeated source is the sum of its branch weights.

For a method, multiply each branch's `wins` by `deployed`. Sum within a group and divide by 144 × 86 to get a probability. Average the 12 probabilities. The primary subtracts `matched` from `rule`. The secondary subtracts `fresh`. The `other_` methods repeat the decision with the E-side observations. A `single` estimate uses `entered` divided by four instead of the deployment weights. `hindsight` uses the best assessment result in each assignment as a diagnostic only.

In `summary.json`, the leave-one-group sequence follows group number. Leave-two results follow combinations in lexicographic order, first (1, 2), then (1, 3) and finally (11, 12). Leave-one-layout results follow the registered assessment panel order. `allocation_distribution` counts all equally likely quota assignments across groups after averaging validation ties. Its horizontal unit is 1/144 of one win summed over the 12 decisions. Divide by 144 × 12 × 86 to recover a success probability.
