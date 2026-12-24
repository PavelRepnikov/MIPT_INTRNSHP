# Read the repair data

Start with [the estimand and allocation rule](PROTOCOL.md). The tables live under `recovery/results/`. The [exporter](../../../engineering/recovery/export.py) creates them in a fresh directory. The [independent checker](../../../engineering/recovery/check.py) reads the files without importing that code. See [reproduction](REPRODUCTION.md) for all commands.

## Keys and units

* `slot` is the one-based original draft position. `pair` is its one-based rank among the randomly selected eligible parents. An empty pair means no edit was requested. Each selected parent has three matched revisions.
* `arm` is `parent` for the baseline, `masked` for a revision without the fault field, `usual` for ordinary feedback and `context` for the additional public diagnostics. A revision never uses another revision as its parent.
* `panel` is the one-based challenge panel number in exported CSVs. The underlying receipt stores zero-based panel indices. `index` is a one-based position within the relevant layout sequence. `scene` is the simulator seed. `layout` identifies randomized physical geometry and poses. `sensor` identifies the raw public frame delivered at reset.
* The matched assessment address is (`slot`, `arm`, `scene`). Match by `scene` when comparing arms. A layout is shared across parents. Repeated starts of the same program do not create independent programs.
* Counts refer to executed or assigned episodes as specified. Wins are binary native insertions. Effects are percentage points (pp). Episode and request timings are seconds. Stage clocks record active coordinator time. Parallel episode times overlap. Empty numeric fields indicate missing measurements or unreached milestones.

## Tables

| File | One row or item | Important fields |
|---|---|---|
| `layouts.csv` | One survey or assessment reset | `peg`, `face`, `target` and `square` indicate whether a helper returned a value on the effective first frame. `alternate` means that only the square fit supplied a target. `neither` means both failed. `default` can include a square fit too. |
| `proposals.csv` | One original or edit request slot | Global order, idea, shuffled priority, edit and test position, origin, model, finish reason, request bytes, usage, validation, syntax, changes and gate. `eligible` describes the parent. A prompt digest covers the exact body. A request digest also binds the slot, arm and parent. |
| `diagnostics.csv` | One assigned challenge evaluation | Every draft and every edit reserves eight positions. Some have no executable source. The raw record path is relative to the restored run. |
| `assessment.csv` | One assigned test position | Actual proposal outcomes before fallback. Includes runnable edits that failed the gate. Use `pairs.csv` for the policy used after the gate. |
| `pairs.csv` | One program per selected parent and arm | Counts for challenge, direct assessment and deployment. `use` names the program actually used. `gained`, `lost`, `cleared`, `fault_to_win` and `new_fault` compare that deployment with the original. The `resolved_*` fields and `any_fault_to_win` describe the proposal before fallback on complete assessment comparisons. |
| `changes.csv` | One proposal and parent on one test start | `before`, `proposed` and `deployed` are distinct outcomes. Measurements compare the actual proposal with the parent. Command and state prefixes are direct comparisons of the two records. |
| `effects.csv` | One contrast | `left` minus `right`. The success comparison uses context minus ordinary. The fault comparison uses ordinary minus context. `primary_p` is populated only for the registered primary test. |
| `sources.json.xz` | One model attempt per `source` key | Compressed JSON containing the exact request, recorded generation, accepted definitions when available and public diagnostics. The common `driver.py.txt` is appended to the definitions to reconstruct the worker bytes. Treat all generated code as untrusted text. |
| `summary.json` | The study | Enrollment, costs, budget, registered estimates and paired counts, supplementary diagnostics, program-level evidence and deterministic example selection. The registered arrays preserve pair order. |
| `manifest.json` | The export | File hashes and table lengths. Independent checks of underlying records require the raw archives. |

## Outcomes and gate

A controller fault is `policy_error`, `invalid_action` or `policy_timeout`. An exception can have an allowlisted class and a line within the generated definitions. `success` means native insertion. `terminated`, `truncated` and `step_limit` without success are completed failures. `interrupted` marks an uncertain reserved attempt. `unavailable` marks a position without an execution, including the rest of a challenge panel after an interruption. Neither missing category counts as an observed clean execution.

The gate first requires a complete revision panel. If any original challenge insertion disappears, the reason is `lost_success`. Otherwise the fault count must drop strictly, or the reason is `no_reduction`. Only `adopt` replaces a parent. This gate acts separately in each condition. Comparing siblings and choosing the best on assessment would change the experiment.

`summary.json` contains both `registered.direct` and `registered.deployed`. Direct success assigns zero wins to missing proposals. In deployed outcomes the parent supplies the results of a rejected or absent edit. Interrupted deployed trials count as zero successes and have explicit sensitivity bounds. The estimates, intervals, exact probabilities and original gate semantics are implemented in [metrics.py](../../../engineering/recovery/metrics.py).

## Motion and repair evidence

`steps` counts accepted commands before the stopping event. `arm_steps` counts commands with any nonzero arm component. The gripper command is separate. `near`, `grasped`, `lifted` and `entered` are first post-action milestone times. They cannot establish native success. A changed action can affect all later physical states.

A continuation needs a nonempty common prefix covering every original command and state hash, plus more commands from the proposal. `common_states` includes the reset. `suffix_arm_steps` counts nonzero arm commands after that exact prefix. A blank means it was not a continuation. A zero value permits gripper commands and continued physical motion.

The `programs` section separates complete direct comparisons from adopted revisions and counts each parent once per arm. `resolved_kept_positive` requires an original held-out fault, at least one original insertion, no new controller faults anywhere and preservation of every insertion. `resolved_no_prior_win` applies the same checks to parents without an insertion to protect. `resolved_with_conversion` additionally requires the revision to turn at least one fault into an insertion, irrespective of whether the parent had another win. Read [the supplementary plan](DIAGNOSTICS.md) before interpreting these overlapping counts.

## Repeated exception sites

The [location check](LOCATIONS.md) publishes `locations/parents.csv` and `locations/revisions.csv` as one row per selected parent and runnable revision respectively. A recurrence in the original requires both the same exception class and line number. Matching an exception in rewritten code requires the same class, enclosing function and stripped line text. Blank lines or comments can change line numbers without changing that text. `same_statement_fault` is a subset of `another_fault`. `continued` is a subset of insertions and completed misses combined. See [the implementation](../../../engineering/recovery/locations.py) for the exact definitions.

## Verification records

The raw archives under `evidence/` contain both ordered journal entries and secondary worker records. Never count them twice. Each `replication/comparisons.csv` row compares one original with its distinct rerun. `first` marks the one row charged for that rerun. A `missing` comparison has no verified repeat. Compressed packets reconstruct full repeat records including elapsed times. Their interpretation is specified in [REPLAY.md](REPLAY.md).
