# Which camera measurement matters at insertion?

**Post hoc development experiment, 15 December 2026 UTC.** We designed this check after examining the registered results. Four searches in B (phase) supplied 109 of its 110 peg successes. The winning edits all modified only `place` and all four contained a call to `robot.track_peg` in that function. The [earlier controlled study](../../experiments/HOUSING.md) also motivated re-estimating the object in hand. Source text cannot establish whether the estimate was actually used or helped. The plan, program hashes and simulator assignments are fixed before collecting **these** development trials. The check cannot change the registered scores. The four programs that motivated the question are a selected sample.

## Intervention

Take **all 30 phase and all 30 fresh** peg selections, including zero scores and identical choices, from the [committed receipt](../../../../studies/study/selection.json). These are the two arms of H4. Test two distinct pieces of public information. One estimates the pose of the peg in the hand. The other estimates the aperture. Restrict changes to direct helper calls in the generated `place` body. Never supply a substitute pose, a new motion, a changed constant, a different driver or additional information.

| Condition | `robot.track_peg` | `robot.peg_opening` |
|---|---|---|
| Full | Original | Original |
| Hide peg | Return `None` | Original |
| Hide opening | Original | Return `None` |
| Hide both | Return `None` | Return `None` |

The [source transformation](../../../../studies/report/refit_plan.py) wraps the precise byte range of each affected call as `(call, None)[1]`. It still computes the original result, including argument evaluation and exceptions. Code outside the range is byte-identical. An earlier estimate in perception, grasp, transport or memory remains available. A call may not execute, a helper can already return `None` and generated code may handle the missing value badly. Report runtime faults and changed action sequences separately. This manipulation measures dependence on the returned value. It does not measure pose accuracy or compare cameras.

For each B selection whose last edit was restricted to placement, repeat all four conditions for its anchor. Verify the same perception, grasp and transport functions. Include all such pairs, regardless of original success. This is a comparison with the immediately preceding version of that function in the selected ancestry. Parent and child may differ in many details beyond the refit. It cannot estimate the effect of granting a permission to an arbitrary parent.

## Budget and accounting

Use the 108 development IDs in 0–127 outside the [ranking panel](../../../../studies/report/ranking/plan.json). None is a registered search, validation or test assignment. Earlier development used these layouts. The comparison is exploratory and has no independent confirmation claim. Randomize program order with Python `Random(2026121503)`. Use each distinct source hash and layout once, charging a single execution even if several selections or conditions use the same code. A function without the relevant call has identical outcomes in those conditions by construction.

Use the original sandbox, matched public resets, eight-worker scheduler, simulator, 100-command horizon and native success predicate. Collect in a separate sealed journal. Stop for unexpected or changed inputs. Count a missing attempted record as a failure with no free replacement and show it separately. The ceiling is 8,400 assigned trials and **zero** model calls. All versions are generated mechanically from recorded autonomous programs.

## Quantities to report

* The main prediction is that B loses successes when the held peg estimate is withheld. Report Full minus Hide peg in percentage points on all 30 selections. Also give Full minus Hide opening and Full minus Hide both. Repeat for E as a context check. Count gains and losses on paired layouts, and changes of action transcript, fault, lifting and peg entry. Report the two-method difference of these changes within matched repetitions.
* Report raw wins across the four conditions for each parent and child. Compare the size of the child advantage with and without the peg measurement. Count whether losses after withholding a measurement can be accounted for by a new program error.
* Use nominal paired intervals, signs and leave-one-out ranges across the 30 matched repetitions for the arm comparisons as in the [ranking study](../ranking/README.md). Identical choices remain paired zeros. The five selected parent comparisons are descriptive. No independence assumption across layouts, correction for multiple comparisons or threshold for declaring a discovery is intended.

An observed effect can motivate a future search intervention. It does not imply that another search would discover the same behavior more frequently or that this experiment provides another held-out test.
