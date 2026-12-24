# What to change in the next autonomous search

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

[Final report](final.pdf) · [Held-out results](results/index.html) · [Verification](REPRODUCTION.md) · [Preflight review](../../PREFLIGHT.md)

**Results from the follow-up.** We completed the [peg feedback pilot](../../engineering/wrist/README.md), including the founder allocation and search diversity checks suggested here. Wrist feedback changed the prompt in 17 of 40 matched groups. Only one group improved in assessment over phase-only editing. The [results](../../engineering/wrist/RESULTS.md) distinguish discovery, selection and transfer. The [repair audit](../../engineering/wrist/retries/README.md) identifies which errors persisted. The [new priorities](../../engineering/wrist/RESULTS.md#5-what-to-improve-next) follow from that evidence. The recommendations below preserve the reasoning and the cost estimates that preceded the new study.

The [main comparison](../../PROTOCOL.md) is closed. It has 30 matched repetitions for each ManiSkill task and five for ToolHang. The goal for another round is to make useful behavior appear in more **independent searches**. All changes below concern the coding agent, its feedback, or its evaluation. Do not initialize a new comparison with one of the unusually successful test programs.

## Where the original hypothesis broke down

A geometry-based edit needs a parent that reaches placement and fails in a consistent way. The model then has to turn an alternative into different motion. Finally the child has to survive selection. Tracing these events gives a different diagnosis on each task.

| Evidence in C | Peg insertion | Procedural kits | ToolHang |
|---|---:|---:|---:|
| Evaluated proposals | 261 | 263 | 36 |
| At least one public placement arrival | 198 | 83 | 0 |
| Placement failed first at least twice but an earlier phase also qualified | 45 | 42 | 0 |
| Eligible proposals | 131 | 7 | 0 |
| Eligible proposals later used as parents | 49 | 2 | 0 |
| Decisions on eligible parents, with reuse | 111 | 8 | 0 |
| Decisions redirected | 1 | 0 | 0 |
| Redirected children retained immediately | 0 | 0 | 0 |

The [candidate rows](../../../studies/report/results/diagnostics/opportunities.csv) and [edit rows](../../../studies/report/results/diagnostics/decisions.csv) have different denominators. In the only switch, peg repetition 6, four of seven placement failures supported changing the grip. The new program was functional and earned zero wins. Both methods selected founder 2. Of 60 primary comparisons, 51 histories stayed identical, five first diverged at an interruption, three at an execution and only this one at the choice of function. All six C–B differences in **selected source** occurred in kits. None began with a geometry decision.

**What moved in the only switch?** The [paired viewer](results/index.html?task=peg&pair=CB&run=6&slot=5) shows each of the eight [physical measurements](results/mechanics/layouts.csv) alongside the code. Four votes offered reachable grip points 69–81 mm toward the white end. The prompt specified the coordinate convention and allowed DeepSeek to change the grip. The generated code explicitly chose the orange end, adding 0.35 peg half lengths along positive X to the gripper target. The measured median change was +0.349. All eight lifts still occurred. On every layout the closest distance to the success region increased, with a median increase of 10.66 mm. Contact with the fixture by the wrist camera occurred on the same one layout before and after the edit.

If testing clearance again, expose the signed difference between the suggested change and the executed movement in the next edit request. Use the already public object and wrist estimates. Keep the evaluator's exact distances private and use them only to audit whether the signal reached the intended action. This separates failure to implement the suggested direction from failure of the recommendation itself.

Even changing that one C job from zero to 100 wins would move the overall result by at most **1.67 percentage points** with the other histories held fixed. The target was five points. At least three such perfect reversals would be needed. That [arithmetic bound](../../../studies/report/results/bottlenecks/summary.json) explains why simply improving the proposed grip has low priority. A mechanism with wider applicability could change which parents enter the search.

## Separate discovery, recognition and control

| Evidence | What it tells us | What to measure next |
|---|---|---|
| No three-founder peg group had a search win. By slot ten, four B groups and one E group had one. | Some late changes matter even when the starting score is uniformly zero. | Count independent searches finding a program that transfers. Keep searches with no wins. |
| Five selected B peg programs won on test, against seven E programs. B had 110 wins against E’s 28. | The mean advantage depends on the magnitude of a few discoveries. It gives little information about how often a new run finds one. | Report the whole distribution of within-search performance alongside the paired mean. |
| For kits, 15 of 30 B selections and 20 of 30 E selections solved at least one test layout. B won 37 times and E won 56. | A steady supply of independent samples is a serious baseline on this task. | Compare allocation to fresh programs and to edits with the same calls, action limits and selection rule. |
| No ToolHang frame was assembled in 2,500 test assignments. | The later wrench operation cannot explain the missing full-task successes. | Measure independent searches reaching a stable assembly before evaluating a policy for later-stage repair. |

These counts come from the [selected ancestries](results/diagnostics/lineages.csv), [searches](results/registered/searches.csv) and [panel rows](results/registered/panels.csv). Repetitions share the layouts. A program with one win out of 100 cannot be called reliable.

### Is the best program passing through the ranking step?

We tested changing a tie break on B and E searches. A rule using more detailed evidence of progress changed 32 of 130 [leader choices](../../../studies/report/ranking/choices.json). Across 640 affected layout pairs, the alternatives scored one win and the original leaders scored three. Three executions were missing, two for the original and one for the alternative. Even scoring the missing alternative as a win leaves the alternative behind. The estimate over all 120 ManiSkill jobs was −0.08 percentage points, with nominal interval [−0.25, 0.09]. This is weak support for spending another iteration on that tie break.

The [wider validation study](race/README.md) asks what happened to the remaining evaluated programs. It compares all 120 phase and fresh archives with the same 40 validation assignments per fold. A more expensive screen and an optimistic maximum measure two different limits on the value of more evidence.

[Validation decisions](race/index.html) · [Paired screening results](race/results/summary.json)

**Broader validation helped, with a firm limit set by discovery.** On the [development folds](race/RESULTS.md), Race gained 30 and lost nine assessment outcomes against Two. Their totals were 134 and 113 wins in 4,800 assignments, a change of +0.44 points with paired interval [−0.12, +0.99]. The effect averaged +0.41 over every screening order on those fixed halves. The more expensive All rule scored 156 at 4.17 times the screening cost. Choosing after seeing each assessment half gives an unattainable 192, only 1.65 points above Two. A better selection rule alone cannot deliver a five-point increase from these archives on this measure.

* **Peg.** Only four of 30 B archives had a program that solved any of these 40 layouts. All four contained a program solving at least eight. Among 30 E archives, five had any positive result and none reached eight. The entire B gain came from [repetition 24](race/index.html?run=24&orders=1), where both folds switched from slot 7 to slot 9. There is little benefit to more elaborate selection when the other 26 searches produced no wins.
* **Kits.** The 30 independent sampling archives had 25 with at least one successful program. Testing every proposal on all 20 screening layouts improved assessment wins from 31 to 56. Most programs had sparse outcomes. [Repetition 22](race/index.html?task=ProceduralKits-v1&method=fresh&run=22&orders=1) shows when four layouts suffice. [Repetition 10](race/index.html?task=ProceduralKits-v1&method=fresh&run=10&rule=all) shows when they miss the stronger option.

**Did it last on different layouts?** We [locked all feasible selections](portability/README.md) and tested them on [200 further starts per task](portability/RESULTS.md). Both screening directions count for every search. Race raised native wins from 970 to 1,169 in 48,000 scored positions, gaining 261 and losing 62. The change was +0.415 points with a nominal paired interval of −0.041 to +0.870. Two previously identified searches accounted for 148 of the 199 net gains. Omitting both matched repetitions left +0.114 points. The larger sample of layouts confirmed that two individual program choices mattered. It leaves substantial uncertainty about the average effect across new searches.

[Peg B repetition 24](race/index.html?run=24&transfer=1#transfer) illustrates the benefit. The chosen placement revision won 74 of 200 times and its parent won 30. [Kits B repetition 13](race/index.html?task=ProceduralKits-v1&method=phase&run=13&rule=race&screen=Y&transfer=1#transfer) illustrates the cost. The four-layout screen chose a program that solved 12 instead of 21. Across both tasks, B minus E moved from +1.300 to +1.288 points. There is little indication that changing this screening rule would consistently favor revision over fresh sampling.

Use the same budget for both arms when testing wider screening. Choosing the best slot using the scoring layouts would overstate what is possible. Keep generation and validation changes separately identifiable.

### When should the agent invest in edits?

After the first three programs, the search can spend its remaining seven slots on revisions or fresh draws. We [fixed a rule](branch/README.md) that uses a public observation the agent already has. Continue with revisions if a single founder reached placement on at least two of the eight layouts. Keep sampling otherwise. It assigned revisions to 22 peg and six kit searches. Both copies of the shared founders yielded [the same decisions](../../../studies/report/branch/choices.csv).

**Promising on peg, inconclusive on kits.** Under the original checkpoint screen, this [allocation](branch/RESULTS.md) achieved 758 of 24,000 positions on new starts (3.16%). Assigning the same number of editing continuations at random within each task would average 595.13 wins (2.48%). The rule scored +0.679 points above that expectation and +0.830 with Race. These are conditional comparisons of existing programs. Across all allocations with this mix, 98.36% scored lower under the original screen. The figure describes these particular programs and starts. It cannot establish how well the rule works in a new search.

Simply editing on peg and drawing fresh programs on kits scored 711 (2.96%). All of the observation rule’s extra wins over this simpler policy came from two peg searches, offset by three fewer kit wins. In [peg repetition 5](race/index.html?run=5&branch=1#branch), founders 1 and 3 each arrived only once. The fresh continuation achieved 34 wins on the 400 positions. The editing continuation achieved zero. In [repetition 17](race/index.html?run=17&branch=1#branch), two founders each reached placement six times. Editing yielded 188 wins against zero. Inspect [all 60 comparisons](branch/results/pairs.csv), including the eight no-repeat peg groups and the six kit groups assigned to editing.

**Test this independently of feedback changes.** Replicate both continuations from identical founder evidence, charge all seven later slots and keep the validation rule fixed. Compare against a task-only decision and a randomized allocation with the same expected number of revisions. If the task-only policy works equally well on new generations, it avoids relying on a sparse arrival signal.

## Priorities for the coding agent

### 1. Ask for a measurable correction after pickup

**Peg insertion.** Four searches in B accounted for 109 of the 110 held-out peg successes. Repetitions 7, 17, 21 and 24 won 24, 41, 28 and 16 of their 100 test layouts. Each successful line of descent ended with an edit to `place` that called `robot.track_peg`. The original prompt already described that helper. Looking for its name in the code cannot tell us whether the robot used its return value.

The [measurement experiment](refit/README.md) removes one returned value at a time in the selected code, preserving the computation and all earlier information. It includes all phase and fresh selections and the immediate parents of five selected placement edits. [Compare the motions](refit/index.html) and inspect [each pair](refit/results/parents.csv).

**The result gives a concrete target for feedback.** Across 30 selections on 108 development layouts each, phase-only code solved 120 of 3,240 assignments. Suppressing the estimated pose of the held peg during placement left 27 wins. The change cost 98 wins and gained five. It changed 558 command sequences, reduced peg entries from 836 to 721 and left lift and runtime-error counts unchanged. The full-minus-masked difference was +2.87 points with nominal paired interval [−0.26, +6.00]. Four searches benefited, 26 tied and none did worse in aggregate. Hiding the aperture measurement alone preserved all native results. The fresh control retained its 39 wins in all four conditions. One missing fresh trial was charged to all conditions equally because they shared that program.

The five selected placement edits took their parents from 25 to 117 wins in total. With the peg estimate hidden in both versions, they went from 14 to 24. In repetition 17 the original placement edit took its parent from 3 to 51 wins. The masked edit took it from 3 to 11. In repetition 24, the parent already used the estimate effectively and the edit broke even. The [full results](refit/results/summary.json) include selections with no helper calls, unchanged actions and zero successes. This post hoc experiment tests reliance on a returned value. It leaves open how often a new search could learn to exploit it.

**How often could this feedback reach a search?** In B, 110 of 181 original peg mutation requests targeted placement. The 110 used 48 distinct parent programs from 20 searches. If feedback needed stable entry measurements on at least two layouts, 76 requests on 33 parents in 16 searches could receive it. The [entry observer](../../../src/search/repair/tracking.py) can also return `outside_approach` **after** it fits a peg but finds its tip outside the region for a clearance vote. Counting these as available measurements gives at least 103 requests on 46 parents in 19 searches. An available fit can be inaccurate.

| Placement edit in B | Stable entry layouts | Fits outside the approach region | Wins with / without held estimate on 108 development layouts |
|---|---:|---:|---:|
| Repetition 7, slot 7 | 2 | 5 | 21 / 4 |
| Repetition 10, slot 5 | 3 | 0 | 0 / 0 |
| Repetition 17, slot 5 | 6 | 0 | 51 / 11 |
| Repetition 21, slot 9 | 0 | 4 | 31 / 5 |
| Repetition 24, slot 7 | 0 | 5 | 14 / 4 |

The first two columns use a parent's eight **search** layouts. The last column uses the child's separate **development** measurements. In two successful lines the original entry filter reported no stable measurement at all. Preserve a reason for uncertainty and give the model the option of waiting for another view. The placement corrections in [repetition 17](refit/RESULTS.md) first differ from the masked actions at command 78 on both illustrated layouts, long after the lift at 41.

<details>
<summary>Recompute the opportunity counts from the released proposals</summary>

```bash
uv run --locked python - <<'PY'
import csv, json
from pathlib import Path
with Path("report/results/registered/proposals.csv").open() as source:
    edits = [r for r in csv.DictReader(source)
             if r["task"] == "PegInsertionSide-v1" and r["method"] == "phase"
             and r["operation"] == "mutate"]
placed = [r for r in edits if r["phase"] == "place"]
def count(group):
    return len(group), len({r["parent_policy"] for r in group}), len({r["job"] for r in group})
print(len(edits), count(placed))
for include_outside in (False, True):
    print(count([r for r in placed if int(r["stable_holds"]) +
                 (json.loads(r["checks"]).get("outside_approach", 0) if include_outside else 0) >= 2]))
PY
```

</details>

**How trustworthy is a new image at placement?** The [wrist audit](PEG_RESULTS.md) reconstructed all 384 parent and layout pairs, before the first placement command. It measured 259 pairs, including all 84 outside the clearance region. The median error in the estimated tip offset fell from 6.47 mm using the original grip to 1.52 mm using the image. Wrist fits improved 223 pairs and worsened 36. Of 122 distinct motion histories, 103 improved. The eight layouts remain shared.

The magnitude of disagreement matters. Where the public estimates differed by at least 3 mm, the image was more accurate in 178 of 182 pairs, including 81 of 83 distinct motions. With less disagreement it helped in only 45 of 77 pairs. At least two large discrepancies were visible for **88 requests from 40 parents in 16 searches**. Three millimeters is a useful scale to report. Using it to trigger a particular action still needs testing. Give the model the signed components and a reason when the fit is absent.

#### Does the estimate help in discarded programs?

The [complete peg archive](uptake/README.md) includes 84 of 260 evaluated B proposals and 30 of 242 E proposals that call the tracker during placement. Those calls appeared in 19 of 30 independent searches **in each arm**. Of 109 evaluated placement revisions in B, 34 introduced a call, 34 retained one and 41 contained none. The number of calls in new proposals partly reflects how often the search revisits the same practice.

The [paired trials](uptake/RESULTS.md) show that the estimate changed motion somewhere in 16 of 30 B archives and five of 30 E archives. Twelve B proposals and no E proposal had a net gain. All twelve came from the same **four searches**, and each had already selected a beneficial program. Counting discarded programs uncovers additional useful revisions within successful lineages. It gives no new lineage that uses the estimate successfully on these 40 layouts.

Three [revisions of the same approach](race/index.html?run=7&measurement=1#measurement) make the point. In repetition 7, slot 7 won 14 times with the estimate and once without it. Slot 9 retained the call but won zero with it and once without it. Slot 10 restored the 14 wins. Across all searches, only five of 34 placement edits introducing a call gained more with the measurement than without it. The next intervention should reward repeatable correction under varied grips and preserve earlier wins. Merely requesting a helper call would miss both problems.

**Could the agent simply learn one offset?** In a [within-parent comparison](feedback/RESULTS.md), we estimated a constant adjustment from the other search starts for each program. It improved median error from 6.47 to 4.98 mm. A current image gave 1.52 mm, beating the adjustment in 229 of 259 comparisons. The mean favored the image in every one of the 19 searches with a comparison. The other 11 yielded no evidence on this question.

**Proposed intervention.** On search layouts only, show the signed disagreement between the predicted tip and the wrist fit immediately before placement. Mark unavailable observations explicitly. The [offline prototype](../../../studies/report/entry_feedback.py) adds this evidence to the parent feedback. All [110 archived requests](../../../studies/report/feedback/results/bytes.csv) fit the existing byte limit, with a median increase of 485 bytes. No request was sent. Measure actual changes of motion and the wins gained or lost on each start. Let the model propose the correction itself. Preserve the existing working pickup unless repeated earlier failures justify changing it. Never supply an insertion offset, target from the simulator, successful controller or a selected test example.

**What would change the recommendation.** If the extra information produces calls to the helper without different actions, inspect how the generated code consumes the value. If motion changes but insertion does not improve, compare estimate reliability and pickup regressions before adding more retries. Verify the effect on new searches. The selected parents are a biased sample of what worked.

### 2. Turn camera failures into model feedback

**Kits.** The [frozen warning check](FRAMES.md) caught all 18 distinct selected sources that failed before moving on at least one test layout. A pair of clear images caught none. Fourteen affected programs still produced wins. A warning during generation would have identified all 540 immediate errors in the 150 selected jobs. The same test cannot diagnose the 657 later errors.

The [backup study](routing/RESULTS.md) separated error recovery from seating. On 276 pairs with a missing target, choosing another generated program reduced errors from 276 to two, yielded 150 lifts and 22 alignments, and seated no pieces. Replacing the flagged programs even on clear images lost a net 16 wins. A hard veto can discard the best program a search ever produced.

The [camera diagnostic](KIT_DIAGNOSIS.md) found the correct center and grid for every one of the 68 returned estimates on the routing panel. On eight of the twelve missing estimates, the extracted set lacked any opening at the correct center. On four it contained the correct grid but the matcher abstained. The [axis correction](KIT_AXES.md) was needed to compare image masks with the geometry of the board. It did not affect any program or score.

On the [second panel](../../../studies/report/race/targets/summary.csv) the combined view located 36 of 40 sockets, all within 1.5 mm and with the correct grid. Two of four misses lacked a detected opening at the correct center and two arose in the matcher. Trying the base image after abstention could recover two. Using only the base image throughout lost 15 good fits. Both checks favor retaining a good initial estimate and obtaining a new view on failure. They leave the seating problem open.

**Proposed intervention.** Run each new source on one development frame with a target and one without. Give the next model request a compact exception class, source line and the missing public field. Charge the next slot as usual. Preserve the original program in the archive and measure which successes the new one retains on the shared search layouts. Test a new view *before* lifting if the target is missing. The visual fit for the loose piece assumes a particular height above the board. Once the part is lifted, estimating a target and tracking an object in hand are different operations.

**What to report.** Count solved and lost layouts, first-command errors, later exceptions and paired native wins on both visible and missing targets. Log how often the changed code recovers a usable estimate. Scoring this estimate against private geometry is allowed only after the control decisions. Measure both the real probe time and the cost of the new prompt. A program that avoids an exception by doing nothing should still earn zero.

### 3. Treat ToolHang as a prerequisite problem

The [lift replay](TOOL_RESULTS.md) exposed two gaps. [Compare the first check against the actual grip](cues/index.html?stream=25) and [inspect the closest approach](cues/index.html?stream=14). Among 57 distinct streams with a native frame lift, 55 held the frame for at least one second. The public observer confirmed none. Even when the frame was lifted, its tip stayed at least 95.9 mm from the stand opening. The grip estimate did reach a visual check in 32 of 57 streams. During those checks, 31 of the 32 had median tip error below 5 mm. A cue for motion could help preserve a pickup without certifying the crossbar orientation.

The stand estimate is a separate issue. The public observer had the correct opening at reset in all 57 streams. The pickup refresh at command 10 cleared the target in 50. All 57 views returned an accurate opening again at command 40. Keep the two estimates on separate refresh schedules and log their ages. Recheck the stand after possible contact.

A [weaker motion check](cues/RESULTS.md) correctly recognized 121 of 185 true frame lifts and produced zero false alarms among 1,595 negatives on 20 new starts. It detected lifts in seven of the 11 programs that ever lifted, all from repetition 1. Six programs accounted for 120 detections. Two programs lifted every time and never triggered the cue. A missing cue is poor evidence that the pickup failed. Treat a detection as positive information to preserve during revision. Substituting it as a final tie break changed none of the 25 search leaders. Both methods selected programs that lifted on 101 of 500 scored assignments. None assembled the frame.

The [stage measurements](results/registered/summary.json) show no successful frame assembly. A five-repetition comparison of how to revise a later phase has little leverage here. In a separate development search, first ask the model to discover pickup, transport and stable assembly of the frame. Let the search retain several distinct action histories that preserve earlier stages. Measure relocalization of the assembled hook before requesting wrench behavior. Evaluate any resulting program from the original reset under the complete native joint condition. Report stage scores separately. No partial score should be presented as a completed ToolHang.

## Engineering changes before another paid study

1. **Reduce incomplete programs.** Of 650 distinct initialization requests, 102 reached the 4,096-token cap. Together with one unrestricted mutation and nine repairs, clipped outputs consumed 458,752 of 3,795,727 generated tokens. Counting shared replies, 239 slots became invalid this way. Compare shorter task instructions and a compact four-function output contract against the original in a small development pilot. Keep four bodies model-generated. Track executable rate, token use and independent success. Raising the cap or allowing a continuation changes the budget.
2. **Let the agent leave a failed repair.** The [retry audit](REPAIRS.md) shows that nine searches from three matched groups spent all seven post-founder slots on one repair sequence. Each had an eligible alternative. Test drawing another parent after two failed retries. The later retries consumed 73 slots, including 25 of the 140 ToolHang editing opportunities. One third retry won a kit layout. Count useful recoveries lost to a switch and evaluate the new search end to end.
3. **Stress the renderer before loading a model.** During search, 13 of 185 kit batches in the first five after entering a kit series or resuming were incomplete, against one of 1,127 later. All ten lost test assignments were in the first five. The [dispatch table](../../../studies/report/results/dispatch/summary.csv) describes a correlation. Another device incident subsequently affected the first peg program in the measurement study. Compare repeated task transitions with task-grouped scheduling on development resets. Record every failure and preserve paired method ordering, timeouts and resource limits. A task-grouped order also changes exposure to model drift, so randomize the task blocks prospectively.
4. **Retain the independent checks.** Keep request digests, isolation, matched resets, action and state hashes, publication of the selection receipt before testing and separate budgets for audits. For every checkpoint, report both attempts charged and work actually observed. A fresh replay cannot replace a timed-out decision. The [missing-work analysis](../../../studies/report/results/interruptions/contrasts.csv) shows why. Lost test attempts alone can move C minus B only between −0.05 and 0.00 points. Allowing a different validation choice broadens this to [−1.72, +1.67]. Allowing interrupted searches to have developed differently broadens it further.

## A decision for the next round

The design below is a proposal. A separate preregistration would specify the final budget and hypotheses.

* **Run a development pilot on independent search seeds.** Start with three fresh founders per task and repetition. Compare phase-only feedback, the proposed feedback and a fresh-sampling control. Keep ten slots, identical helper APIs and the same simulator panel for matched searches. Keep the original diagnostic measurements in both editing arms. Add the proposed evidence only to the intervention prompt. Keep the validation rule fixed across all three. Test each mechanism on its intended task before pooling anything.
* **Measure the chain.** For each arm report parents reaching the relevant stage, informative observations, proposals whose commands change, search wins gained and lost, programs retained, positive validation scores and final native success. A zero at an intermediate stage can make a later comparison uninformative. If the intervention could not reach the five-point target even with perfect outcomes in all changed searches, redesign it before commissioning a large study.
* **Allocate the pilot budget to search diversity.** At 30 repetitions and 100 starts, differences between search pairs accounted for 91–93% of the variance of the mean in two [peg development comparisons](next/RESULTS.md). With 19,800 simulation assignments across three methods on peg alone, 40 repetitions × 45 final starts reduced the estimated spread by 7–9% compared with 30 × 100. That raises the request ceiling from 720 to 960. The [calculator](next/results/index.html) explores both limits. These estimates apply to redraws of the existing programs and layouts.
* **Size the next study from whole searches.** The distributions here have many zeros and a few very large effects. Simulate coverage and power with that structure, shared layouts and likely changes in exposure. Choose the repetitions, cost ceiling, primary comparison, stopping rule and handling of ties before committing held-out IDs. A three-arm comparison at 30 repetitions on each of two tasks would cost 1,800 proposal slots and 39,600 simulator assignments before audits, using 8 search, 2 × 20 validation and 100 test layouts per job. This is a cost illustration, without a claim of adequate power.
* **Keep discovery separate from confirmation.** Update code only on development evidence. Use new randomized search, validation and test panels, protect kit board identities including the boards used for [wider validation](../../../studies/report/race/plan.json) and [new starts](../../../studies/report/portability/plan.json), and reserve untouched layouts before optimization. Reusing the 100 scored layouts to improve or stop a method would turn them into development data. If findings motivate another revision, start another versioned round with a new reserve.

The immediate question is how often a new search discovers an effective correction from its own observations. One unusually capable program, a recovered camera fit or a lower exception rate cannot answer it.
