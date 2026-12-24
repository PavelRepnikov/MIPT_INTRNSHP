# Can sensor evidence pick a better program from the same search?

> [Current setup](../../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

**Prospective supplementary check, 14 December 2026 UTC.** This plan was written during the first block of the main search. We had seen operational counts, the [preflight evidence](../../../PREFLIGHT.md), the shared worker exits and a [graphics interruption](../../study/DEVIATIONS.md). No official validation or test episode had run. The decision to examine reliable progress also follows the [earlier development pilots](../../experiments/OBJECTS.md#results). This check cannot change an official proposal, leader, selection, score or estimate.

## Motivation

In the [current progress score](../../../../src/search/monitor.py), a valid failure can earn 900 points by carrying an object. A reliable delivery to the target and a carry in the wrong direction can tie. The peg search already breaks native ties by the number of placement arrivals. Kits and ToolHang lack this preference. An agent choosing a parent may want evidence that a grasp survived transport on several layouts. The sensor monitor can also be wrong.

Test a narrow, actionable prediction. Given the same generated programs and eight search layouts, a tie rule favoring repeated stable arrivals raises average native success on a separate development panel. Compare the two **final search leaders**, before validation. This is feasible without regenerating replies. It measures the effect of replacing the last ranking decision in a fixed archive. It cannot measure how choosing different parents would change future search.

## Frozen comparison

Use every B (phase) and E (fresh sampling) search in the main schedule. These are the two arms of the autonomous-discovery contrast. There are 130 paired jobs in 65 matched groups. Exclude no group, including those with no success, no eligible mutation or no alternative. C remains in the main and mechanism analyses. Use the same candidate set from all ten slots in each job, including only complete proposals with status `evaluated`.

- **Original** selects the [registered search leader](../../../../src/search/population.py) at slot ten. Compare its hash with the sealed checkpoint. Never consult validation to decide which program to carry forward.
- **Alternative** maximizes this ordered list of counts. Compare values left to right and stop at the first difference. The [pinned scorer](../../../../studies/report/rank_plan.py) uses the recorded public evidence and the same native search results. Each scene casts at most one vote at a given level.
  1. Native successes.
  2. Valid episodes with observer evidence of transition to a second operation (ToolHang).
  3. Valid episodes reporting placement arrival and a stable grasp for the current operation.
  4. Valid episodes reporting placement arrival in either operation.
  5. Valid episodes reporting transport in either operation.
  6. Valid episodes (no runtime error, timeout or invalid action).
  7. Original summed public progress.
  8. Earlier slot.

No rank can sacrifice a native search success. No private milestones, layouts, success labels outside search or additional requests enter this choice. Preserve every candidate's ranking vector and commit the [plan](../../../../studies/report/ranking/plan.json) before the end of search. Freeze all choices in Git after the search seal and before beginning validation. The main validation still evaluates the two originally specified checkpoints for **each** method. The alternative is absent from that path.

## Development evaluation after the official results

Use the [scheduled](../../../../studies/report/ranking/plan.json) 20 development scenes per task. Shuffle IDs 0–127 separately in registered task order with a single Python `Random(2026121412)`. Take the first 20 except on kits, where we take the first board of each of the 20 shapes in shape order. All scenes are outside the three official panels. Previous pilot work used this development range, so any improvement needs a new, independent test before claiming generalization.

After the official test is sealed and the registered estimates are exported, run only the frozen programs in this check. Use the same isolated evaluator, sensors, reward, action limits, matched frames, error treatment and machine. Allocate no new model calls and at most 5,200 simulator episodes in a separate journal. A common program, including two empty choices, has paired difference zero by construction. Do not spend or impute absolute scores on identical choices. For unequal choices, evaluate each distinct program once per task and layout. Reuse an identical observation of the same frozen policy for all pairs referring to it. Do not credit a retry for an uncertain execution. A lost assignment or worker error scores zero. An inconsistent record stops verification.

### Estimands

Compute the alternative minus original native rate over the 20 layouts for each job in percentage points. Average B and E within a task and repetition. Average peg and kits equally within each of the 30 matched repetitions. Report the mean, the paired differences, wins, ties, losses, leave-one-out range and the nominal paired interval with the main study's full-range fallback for a constant sample. Report ToolHang separately over five repetitions. Show task and arm counts of changed leaders and contributions to the overall effect. Conditional scores on different leaders alone describe a selected subgroup.

As diagnostics, compare first-object lift, task milestone and runtime fault rates in the same way. The milestones are entry on peg, planar alignment including yaw on kits and frame assembly on ToolHang. A proxy gain alone cannot support a claim about native success. A zero result can reflect unchanged leaders, incorrect sensor evidence or missing capability throughout the archive. Distinguish those explanations with the search and diagnostic ledgers. This is a new exploratory study on reused development data and a fixed set of programs.

```bash
uv run --locked python -m report.rank_plan freeze
git add -- report/ranking/choices.json
git commit -m "Freeze the independent development ranking comparison before validation"
uv run --locked python -m report.rank_plan verify
```

The first command is for the original collection only. Verification reconstructs the choices from the search seal alone.
