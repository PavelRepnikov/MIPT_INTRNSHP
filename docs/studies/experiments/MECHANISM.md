# Can sensor evidence choose the right edit?

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

**Step 8 on development scenes.** DeepSeek produced working peg policies in [three of 24 independent searches](#did-the-search-improve-on-its-founders). The best reached [4/8 search layouts](results/discovery/insertions/1116-10.py.txt). The selected programs scored [2/96 on the research panel](#what-transferred-to-different-layouts), both from original founders on the same layout.

**A separate [check on 104 other development layouts](TRANSFER.md) found that the later leaders kept all 20 founder wins and gained 64.** Search 1116 contributed 59 gains. [Compare the first gain](results/transfer/index.html#1116-16). This check used frozen programs and no model calls. All original scores below are unchanged.

**The clearance flag did not identify a benefit from editing the grasp.** All four flagged parents scored zero under both permissions. No edit in the [paired comparison](#did-a-grasp-edit-help-when-recommended) recovered a failed layout. One unflagged parent accounted for the entire interaction of −0.89 percentage points.

[Insertion viewer](results/discovery/insertions/index.html) · [Paired viewer](results/discovery/paired/index.html) · [Frozen design](MECHANISM_PLAN.md) · [Reproduction](#reproduce-the-study)

## Did the search improve on its founders?

We scored [24 independent searches](../../../studies/experiments/configs/peg-mechanism.json) with the fixed [fifth pilot](FEASIBILITY.md#fifth-pilot-result) procedure. Each began with three new DeepSeek Flash proposals. The phase-only rule B selected edits. The clearance rule C recorded what it would recommend. A flag never forced a grasp edit during this collection.

The [search curves](../../../studies/experiments/results/discovery/curves.csv) show **3/24** searches with a successful program. Compare the best of the first three proposals with the best of all ten on the eight layouts used for evolution.

| Search | Best founder | Best by proposal 10 | Layouts solved by best final search program |
|---|---:|---:|---|
| 1112 | 0/8 | 1/8 | 43 |
| 1116 | 1/8 | 4/8 | 0, 2, 17, 43 |
| 1122 | 1/8 | 2/8 | 2, 43 |
| Other 21 | 0/168 | 0/168 | — |
| **Across searches** | **2/192** | **7/192** | **Mean best success grew from 1.04% to 3.65%** |

These are best-so-far counts on eight repeatedly used layouts. The independent unit is one search. The simulator used the same eight layouts throughout. The comparison gives the later programs more chances. It cannot establish that mutation beats seven additional independent founders.

Across all 1,920 search assignments, **16** episodes succeeded in **11** distinct programs. Ten were on layout 2 and four on 43. One each occurred on 0 and 17. There were 15 distinct successful pairs of layout and command sequence. No success on layouts 1, 3, 23 or 42. A repeated success on the same layout still earns search credit.

- Of **149 fresh mutations**, four improved the parent's count, four reduced it, and 141 tied. We count a rejected proposal as zero. The separate 19 retries contribute to the budget and can enter the archive when valid.
- Of the 16 successes, two came from founders, five were recovered failures and nine retained a parent's success. The fresh edits lost four successes elsewhere. Nine fresh edits had the same action and outcome hashes as their parent across the entire panel, including one that retained a success.
- The [proposal audit](../../../studies/report/discovery.py) recomputes these numbers as `search_progress` for the new cohort. They describe adaptive search histories on the ranking layouts. The comparison on different layouts with new sibling edits appears below.

### Which instructions led to success?

We checked the [founder prompts](../../../src/search/population.py) after seeing the successful programs. Each instruction appeared once per search, eight times in each starting position. All three request templates matched the fifth pilot. The 72 replies were distinct. Seven were rejected. The 65 accepted programs had distinct syntax trees and none matched the 323 programs that ran in Step 7. Five of the 65 produced errors on all their trials.

| Instruction | Founder episodes completed / assigned | Lifts | Entries | Founder wins | Later requests | Search wins including descendants | Lineages with a win |
|---|---:|---:|---:|---:|---:|---:|---:|
| Near the center | 176/192 | 114 | 33 | 0 | 57 | 0 | 0/24 |
| Toward the white end | 176/192 | 114 | 17 | 2 | 58 | 16 | 3/24 |
| Choose from dimensions | 168/192 | 90 | 22 | 0 | 53 | 0 | 0/24 |

Lifts and entries refer to the original founder trials only. Later requests inherit the instruction of the first ancestor by following parent links, even when a later edit changes the grip. We include retries. The [offline audit](../../../studies/report/provenance.py) rebuilds the groups from the actual prompts, with all counts under `cohort_founders.by_instruction`.

Center and white-end founders produced the same number of lifts. Center founders made more entries. Only the white-end lineages completed insertion. This observation is exploratory. The prompts also differed in advice on timing, wrist orientation and transitions. We selected descendants by their performance and exposure varied. The 16 successes came from just three independent lineages.

## What transferred to different layouts?

The [episode ledger](../../../studies/experiments/results/discovery/episodes.csv) separates three panels. Each checkpoint used four validation layouts. Only the selected program ran on four other research layouts. The official panels remain unused.

| Evaluation | Assigned | Executed | Lift | Entry | Native success |
|---|---:|---:|---:|---:|---:|
| Search, all proposals | 1,920 | 1,792 | 1,449 | 340 | 16 |
| Validation after 5 requests | 96 | 96 | 92 | 18 | 0 |
| Validation after 10 requests | 96 | 96 | 92 | 18 | 0 |
| Selected program on research layouts | 96 | 96 | 92 | 28 | **2** |

All 24 validation decisions tied at zero. The [fixed rule](MECHANISM_PLAN.md#size-and-stopping) selected the earlier checkpoint in every case. In 1112 it advanced founder 3. In 1116 and 1122 it advanced founder 2. Both of the latter programs completed **layout 11**, [one in 57 commands](results/discovery/insertions/1116-2-11.mp4) and [the other in 99](results/discovery/insertions/1122-2-11.mp4). Layouts 8, 9 and 10 had no successes.

The selected programs averaged 2.08% success on the four research layouts. Both successes came from original founders. The three mutations that produced the best search programs never ran on these four layouts. The results show how a search can improve while the checkpoint rule discards the gain. We kept the original selection and scoring budget. A [supplementary comparison](TRANSFER.md#all-searches-and-all-remaining-development-layouts) then tested the leaders after three, five and ten requests on the remaining layouts.

## What the model discovered

The following cases were chosen after scoring. [Step through the recordings together](results/discovery/insertions/index.html), [inspect all proposal histories](results/discovery/searches.html) or [reproduce the measurements](../report/README.md#successful-peg-programs). Open the HTML files from a checkout. The larger camera is for presentation. Only the two smaller images, depth, camera calibration and proprioception were available to the policy.

The three lineages below started with the same suggestion to explore gripping toward the white end. All three founders moved their grasp point from the peg center by 55% of the measured half length toward that end. The instruction contained no such offset. We provided the object detector, wrist fitting routines, inverse kinematics, a phase driver and the prompt. DeepSeek chose when to call the tools, computed targets and issued actions. No human controller or previously generated solution entered the prompts.

### How 21 remaining actions changed the outcome

In search **1112** the first eligible decision was at proposal 4. It selected founder 3 with zero votes from eight placement failures. This is the parent for the separate paired experiment.

The [successful edit](results/discovery/insertions/1112-6.py.txt) came at proposal 6, from [proposal 4](results/discovery/insertions/1112-4.py.txt). The edit changed only `place`. On all eight search layouts the actions and physical states were identical through command 79. Both programs perceived the peg in one command, spent 47 on pickup and 31 on transport, and lifted on every layout.

| Program on layout 43 | Approach | Settle | First possible insertion command | Observed outcome |
|---|---:|---:|---:|---|
| [Parent 4](results/discovery/insertions/1112-4-43.mp4) | 18 | 4 | 102 | Timed out at 100 without entry |
| [Child 6](results/discovery/insertions/1112-6-43.mp4) | 14 | 2 | 96 | Entry at 97, success at 99 |

The child also reduced the target standoff from 15 to 12 mm, permitted a second attempt to refit the opening, and changed the handling of the held object estimate. We cannot isolate the effect of the shorter approach. Layout 0 registered entry but never achieved success. Proposals 7 and 8 failed the edit check because they left `place` unchanged. The permitted retry at 9 ran and lost the success.

### How one success grew to four

Search **1116** started with a [working founder](results/discovery/insertions/1116-2.py.txt). Its first eligible mutation selected this program at proposal 5 with zero votes in seven placement failures. The table shows every attempt. Entry is a private evaluator milestone. The native predicate determines success. Every proposal received the same eight search layouts.

| Proposal | Parent | Function changed | Lift | Entry | Success | Layouts solved |
|---:|---:|---|---:|---:|---:|---|
| 1 | — | Founder | 0 | 0 | 0 | — |
| [2](results/discovery/insertions/1116-2-2.mp4) | — | Founder | 8 | 3 | 1 | 2 |
| 3 | — | Founder | 7 | 7 | 0 | — |
| 4 | 3 | `grasp` | 7 | 4 | 0 | — |
| 5 | 2 | `place` | 8 | 4 | 0 | — |
| 6 | 5 | `place` | 8 | 4 | 0 | — |
| 7 | 2 | `place` | 8 | 3 | 0 | — |
| [8](results/discovery/insertions/1116-8-2.mp4) | 2 | `place` | 8 | 2 | 1 | 2 |
| [9](results/discovery/insertions/1116-9-43.mp4) | 8 | `place` | 8 | 6 | 2 | 2, 43 |
| [10](results/discovery/insertions/1116-10-17.mp4) | 9 | `place` | 8 | 7 | 4 | 0, 2, 17, 43 |

Two edits of founder 2 lost layout 2. A third, [proposal 8](results/discovery/insertions/1116-8.py.txt), retained it and requested a wrist estimate of the opening. [Proposal 9](results/discovery/insertions/1116-9.py.txt) also checked the peg against the hand at the same instant, then computed a time allowance for translation and rotation. [Proposal 10](results/discovery/insertions/1116-10.py.txt) separated the final approach from insertion and budgeted each independently. It recovered [layout 0](results/discovery/insertions/1116-10-0.mp4) and [layout 17](results/discovery/insertions/1116-10-17.mp4) while retaining both prior successes. Compare the parent's failures on [0](results/discovery/insertions/1116-9-0.mp4) and [17](results/discovery/insertions/1116-9-17.mp4).

The [saved traces](results/discovery/insertions/trajectory.csv) let us inspect how the changes affected the actual motion. On layout 17 the first different action was 68, the child entered at 81 and completed insertion at 89. On layout 0 it first differed at 52 and succeeded at 71. Each trajectory ends when the simulator accepts the peg head or reaches the 100-action limit. Success does not require the robot to open its fingers.

### An alternative route through feedback

In search **1122**, founder 2 [completed layout 2 at action 100](results/discovery/insertions/1122-2-2.mp4). Its first eligible mutation came at proposal 5 with zero votes from seven placement failures. Proposals 5, 6, 7 and 8 each retained that one success. [Proposal 7](results/discovery/insertions/1122-7.py.txt) moved part of the calculation earlier in the function while leaving all commands and physical state hashes unchanged across eight layouts. It passed the source check. The archive groups identical action sequences and outcomes before parent selection.

The [last proposal](results/discovery/insertions/1122-10.py.txt) changed `place` in [proposal 5](results/discovery/insertions/1122-5.py.txt). It estimated the peg position from forward kinematics and the stored attachment. It added the residual to the requested hand position, limiting the correction to 20 mm. It also revised the fallback for an unreachable target. On layout 43 the [parent](results/discovery/insertions/1122-5-43.mp4) reached entry at action 92 but timed out. The [child](results/discovery/insertions/1122-10-43.mp4) first diverged at action 77, reached entry at 86 and passed the native check at 96. It retained [layout 2](results/discovery/insertions/1122-10-2.mp4). This is an example of a feedback term invented by the model. The observed difference combines all changes in the edit.

## What failed during collection

The [complete trial ledger](../../../studies/experiments/results/discovery/episodes.csv) separates attempts from assignments. Of 240 replies, 212 programs produced at least one ordinary execution, 12 failed on every layout and 16 were rejected before execution. Eight rejections left the required function unchanged. Six replies ran out of completion tokens. Two other rejections involved invalid program structure or an undefined name. Rejections consumed their original allocations.

One failure recurred across searches. In search 1107, proposals 3–8 all asked `robot.landmarks` for an unsupported object named `block`. Proposal 2 of 1109 did so too. All 56 assignments raised `ValueError` at that call before moving. This is a useful target for improving the interface between model and evaluator. It also shows why the budget counts attempts. The five repeated failures in 1107 alone cost 40 assignments. None of the 272 programs executed in the five earlier peg pilots contained that exact call.

The [retry record](../../../studies/experiments/results/discovery/repairs.csv) measures repeated errors by matching outcome, exception and action count on each layout. It cannot generally diagnose the underlying cause. We inspected the traces and corresponding source in the case above. No prompt or implementation was changed during collection.

## Which parents entered the paired study?

We specified the [sampling procedure and stopping rule](MECHANISM_PLAN.md) at revision `7d10f27`. We took the first eligible **decision**, before seeing its resulting edit. No validation score, research score or subsequent child determined the choice.

- Placement was the earliest repeated failure in **104/149** fresh decisions. A redirect would have applied in **25/104** (24.0%). This uses repeated decisions and excludes retries. The earlier estimate of 10/35 for the random baseline remains a separate [Step 7 estimate](FEASIBILITY.md#fifth-pilot-result).
- The **24** searches supplied **4 flagged, 14 unflagged and 6 empty** first-parent outcomes. The pilot projection was 4, 12 and 8. We used one parent per qualifying search. Searches 1101, 1104, 1108, 1115, 1118 and 1123 contributed no parent and remained in the costs.
- The flagged first parents came from searches 1102 (4/7 votes), 1110 (5/8), 1113 (5/8) and 1119 (6/8). They needed two votes and a strict majority of all placement failures. Search 1107 had 3/7. Search 1103 was the only first parent with neither a redirect vote nor a clear check. It stayed in the unflagged group.
- Eighteen distinct sources qualified. Two already solved one search layout each, both unflagged. The anchor in 1112 was founder 3. In 1116 and 1122 it was founder 2. Selecting the highest-scoring descendant of each would answer a different question.

The [prospective record](../../../studies/experiments/results/discovery/peg-paired-predictions.json) fixes the parent hashes, first decisions, votes, prompt hashes, randomized order and empty searches. The [archive](../../../studies/experiments/results/discovery/peg-mechanism.tar.xz) retains every original model response and evaluation record. We reserved eight other development layouts (12–15 and 60–63) for this comparison. Older engineering studies used these IDs.

Each parent had two independent grasp replies and two placement replies. The prompts included identical public evidence and the same clearance recommendation. Only the name of the permitted function changed. We asked for one replacement function. We did not share the results between sibling edits or allow retries. The experiment measures what happens when we enforce different edit permissions with the same information. It cannot identify the effect of showing versus hiding the geometry advice.

## How we compared the edits

[All assigned trials](../../../studies/experiments/results/discovery/paired/trials.csv) · [One row per parent or empty search](../../../studies/experiments/results/discovery/paired/parents.csv) · [Native estimates](../../../studies/experiments/results/discovery/paired/summary.json) · [Every request](../../../studies/experiments/results/discovery/paired/requests.csv)

The [precommitted prediction](../../../studies/experiments/results/discovery/peg-paired-predictions.json) has digest `9f3f51209a75ec7f185d05c6626e81725b509c0e1ee92b516f177d97e77ae25f` for the full frozen design. The prediction entered Git at `cd35c57` before the first paired request. The order used seed 20261214 with each job ID. Twelve parents received a grasp request first and six received a placement request first. All 72 replies were recorded before simulation. Each permission had 36 requests, two per parent, and a maximum of 4,096 generated tokens per reply. The calls were separate samples. A hosted model can still return the same text twice.

**Assignment costs matter.** Of 36 grasp replies, seven left the function unchanged. Two of 36 placement replies did likewise. The two grasp replies in 1109 were identical to each other. Both failed the syntax check for a change. We counted all nine unchanged replies as zero across their 72 assigned episodes and made no replacement requests. All other replies passed the program check. The original 18 parents and 63 accepted edits accounted for 648 executions.

| Parent group | Original programs | Grasp replies accepted | Place replies accepted | Trials executed / assigned |
|---|---:|---:|---:|---:|
| Flagged | 4 | 8/8 | 7/8 | 152/160 |
| Unflagged | 14 | 21/28 | 27/28 | 496/560 |
| **Total** | **18** | **29/36** | **34/36** | **648/720** |

Each parent contributes a rate over eight scenes. Its two edits per permission contribute a rate over sixteen assignments. We compare the grasp rate G with the placement rate P for the same parent. The primary contrast is the mean G − P in flagged parents minus the mean G − P in unflagged parents. Whole parents are resampled separately by group 10,000 times, with the eight layouts fixed. Each parent has the same weight within its group. A useful recommendation also needs a grasp advantage in flagged parents themselves.

## Did a grasp edit help when recommended?

**No gain appeared in the flagged group.** Every original and every edited program there failed all eight layouts. None of the 72 edit requests in either group recovered a layout its parent had failed. For the only two parents with a success, an edit could retain that success or lose it.

| Group | Parents | Unchanged | Grasp (G) | Place (P) | Mean G − P in percentage points | 95% parent bootstrap interval |
|---|---:|---:|---:|---:|---:|---:|
| Flagged | 4 | 0/32 | 0/64 | 0/64 | 0.00 | [0.00, 0.00] |
| Unflagged | 14 | 2/112 | 3/224 | 1/224 | +0.89 | [0.00, +2.68] |
| Inconclusive only, included in unflagged | 1 | 0/8 | 0/16 | 0/16 | 0.00 | Too few parents |

The **interaction was −0.89 percentage points** (95% interval [−2.68, 0.00]). H3 predicted a positive interaction and a benefit within flagged parents. The data support neither. The collapsed interval in the flagged group reflects a floor effect. Four all-zero parents cannot establish that the edits perform equally well. The intervals condition on the eight layouts and the observed replies.

All six successes, including two from unchanged parents, occurred on **layout 60**. Each successful original gives each edit type two opportunities to retain that success.

| Search | Unchanged | Grasp copies retained | Place copies retained | G − P in percentage points |
|---|---:|---:|---:|---:|
| 1116 | 1/8 | 2/2 | 0/2 | +12.50 |
| 1122 | 1/8 | 1/2 | 1/2 | 0.00 |
| Other 16 | 0/128 | — | — | 0.00 |

Both grasp edits in 1116 reproduced **every command** of the successful parent on layout 60. One placement reply made no code change. The other diverged on command 52 and timed out. In 1122 the successful grasp edit also reproduced every command. One placement edit diverged on command 74 and succeeded at 97, two steps earlier than the parent. The other diverged at 76 and failed despite entering. One grasp reply made no code change.

The two grasp requests per parent together lost one of four possible wins, and the two placement requests lost three. Among unflagged parents the corresponding changes from the original were −0.45 and −1.34 percentage points. Both changes were zero among flagged parents. As a sensitivity check after scoring, omitting either parent 1116 or layout 60 makes the interaction exactly zero.

### Did the edits change what the robot did?

| Group | Edit | Pairs with complete motions | Identical commands | Median first changed command when different | Range |
|---|---|---:|---:|---:|---:|
| Flagged | Grasp | 64 | 0 | 2.5 | 2–9 |
| Flagged | Place | 56 | 8 | 78 | 72–88 |
| Unflagged | Grasp | 168 | 56 | 4 | 2–49 |
| Unflagged | Place | 214 | 25 | 79 | 30–97 |

Of the 502 comparable child trajectories, **89** matched every action of their parent. A change to source code can leave the motion unchanged. All 64 grasp-edit trials for flagged parents changed at least one action, so the lack of gain here cannot be explained by identical motions.

The 648 executions ended in six successes, 640 timeouts at the horizon and two policy errors. In 1112, placement reply 2 read `lm` after finding a cached target and skipping its assignment. It failed after 85 and 91 commands on layouts 13 and 61. The errors and the 72 assignments to unchanged programs count as failures in the primary estimate. They are excluded from the motion comparisons below.

## What changed in the simulation?

[Replay measurements](../../../studies/experiments/results/discovery/paired/approach.json) · [Explore individual trials and code changes](results/discovery/paired/index.html)

We reexecuted all **648** numbered original and child episodes and matched all **64,678** actions, **65,326** state hashes and six native successes. Only the evaluator recorded contact and distance during replay. The model never saw these measurements.

**Entry does not imply insertion.** The peg head can pass the face of the opening with substantial distance left to travel. At each step we measured the shortest distance from the head in hole coordinates to the region where the simulator would count a success. The axial coordinate must reach −15 mm or farther and both lateral coordinates must be within the hole radius. We checked the native decision before rounding each episode's minimum to 0.01 mm. The median below is over those minima. A median of two central values can have a third decimal place.

| Group | Program | Lift | Entry | Complete | Median gap (mm) | Closer | Same | Farther | Camera | Finger |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Flagged | Original | 32 | 16 | 32 | 94.115 | — | — | — | 11 | 0 |
| Flagged | Grasp | 64 | 15 | 64 | 96.350 | 25 | 1 | 38 | 49 | 0 |
| Flagged | Place | 56 | 26 | 56 | 99.340 | 22 | 8 | 26 | 19 | 0 |
| Unflagged | Original | 112 | 35 | 112 | 92.165 | — | — | — | 28 | 1 |
| Unflagged | Grasp | 168 | 57 | 168 | 95.205 | 63 | 58 | 47 | 70 | 2 |
| Unflagged | Place | 216 | 59 | 214 | 102.140 | 74 | 36 | 104 | 35 | 2 |

Lift and entry count an event at most once in **all executions**, including the two that later errored. The remaining columns use complete, error-free original trajectories or original–child pairs only. Closer, same and farther compare the minimum gaps on the same layout. A camera or finger contact counts once per trajectory when any point of contact with the fixture exceeds the [impulse threshold](../../../benchmarks/repair_pilot.py) of 10⁻⁶. The contact columns can overlap.

For flagged parents, grasp edits came closer on **25/64** comparable trials and placement edits on **22/56**. They also moved farther away on 38 and 26 trials. None of the flagged originals or edits came within 5 mm of success. These programs could grasp and lift reliably while missing much of the required insertion depth.

### When did a grasp edit introduce contact?

We examined changes in camera contact after seeing the aggregate counts. An edited program can avoid contact by never getting close enough. A contact alone does not establish why a trajectory failed.

| Group | Edit | Complete pairs | Contact only after edit | Contact only before edit | Contact in both |
|---|---|---:|---:|---:|---:|
| Flagged | Grasp | 64 | 28 | 1 | 21 |
| Flagged | Place | 56 | 1 | 4 | 18 |
| Unflagged | Grasp | 168 | 30 | 8 | 40 |
| Unflagged | Place | 214 | 0 | 19 | 35 |

A flagged parent predicts an obstruction at a **desired** pose on the search layouts. Actual controls may reach a different pose on the paired layouts. Among flagged parents, the original camera touched the fixture in 11/32 trials. Repeating each original for its two grasp comparisons gives 22 contacts in 64 pairs. The edits introduced 28 new contacts and removed one, increasing the count to 49/64.

Three distinct parents account for the 28 new contacts. Search 1102 contributed eight, 1113 ten and 1119 ten. In 1102, the original entered on seven of eight layouts with no camera contact. Its two grasp edits moved farther from the goal in all 16 comparisons and entered only twice. In 1113, grasp edits moved closer in 14 of 16 comparisons despite ten new contacts. In 1110, the original already made contact on all eight layouts. Its grasp edits removed one instance out of 16 and still failed every time.

We controlled which function could change. We did not constrain the model to adopt a suggested grip or verify that it would execute that grip. The comparison tests whether the permission helps the search under the given prompts. It leaves open whether reliably executing a particular alternative pose would improve a given trajectory. A [follow-up analysis](GRIP_AUDIT.md#what-the-robot-actually-did) found that five of the eight flagged grasp edits held the peg toward the orange tip. All 20 reachable alternatives in these prompts pointed toward the white end.

## Cost and limits

| Stage | Requests | Input tokens | Output tokens | Assigned | Executed | Commands | Active seconds |
|---|---:|---:|---:|---:|---:|---:|---:|
| 24 independent searches including validation and scoring | 240 | 1,219,579 | 341,447 | 2,208 | 2,080 | 198,353 | 3,862.6 |
| Matched edits with original programs | 72 | 478,572 | 63,616 | 720 | 648 | 64,678 | 1,007.6 |
| **Step 8** | **312** | **1,698,151** | **405,063** | **2,928** | **2,728** | **263,031** | **4,870.2** |

All 2,728 simulator attempts have episode records. We counted all 16 rejected collection proposals and all nine unchanged replies in the paired stage. Each consumed a request and eight trial assignments. No Step 8 batch was interrupted. The collection included 4,039 diagnostic IK calls and 171.6 seconds of geometry computation within the total time. The 24 searches used about 161 seconds per search. Including the six searches with no parent, one first eligible parent cost 13.3 requests on average before sampling the four children.

The [cost ledger](../../../studies/experiments/results/discovery/costs.csv) includes the integration trial and all development pilots as well. Across these stages the model received 669 requests (3,266,149 input and 855,835 output tokens). Of 5,968 assignments, 5,528 were attempted and 5,527 have complete episode records with 694,018 actions. Active time was at least 12,088.5 seconds owing to the [interrupted pilot](FEASIBILITY.md#fifth-pilot-result). Video recording, verification and simulator replays are excluded. The ledger contains token counts, with no cache billing breakdown.

[Independent simulator verification](../report/README.md#checking-every-saved-execution) matched all 5,527 recorded episodes from the live studies, including 694,018 commands and 699,545 state hashes. The [transfer check](TRANSFER.md#cost-and-reproducibility) has its own assignments and ledger.

## What to test next

The [supplementary panel](TRANSFER.md) measures gains over the best founders within the observed searches. A matched comparison with fresh samples remains open. An informative next comparison would give fresh searches the **same total request and simulation budgets**, with either mutation after three founders or fresh proposals throughout. Score the best founder and the final leader on a separate development panel in both conditions. Specify ties, rejection costs and the panel before generating replies. This would test whether editing adds value beyond extra samples and whether the improvement transfers. Preserve the current outcomes and keep the official panels untouched.

The paired test changes one permission at one decision. It does not measure the effect of the rule on an evolving population. Selecting the first eligible parent keeps lineages separate, but the result is specific to parents that reach placement early enough. Other tasks still need a supply of such programs. The [Step 7 pilots](OBJECTS.md) found none for kits or ToolHang. We have no calibrated clearance rule for D2.

## Reproduce the study

Use the [clean-checkout instructions](../report/README.md#autonomous-discovery-journals). The original journals include every request and response. Use a full checkout with Git history to confirm which designs and predictions were committed before the results.

```bash
uv run --locked python -m report.autonomous --history
```

The offline check reconstructs the original prompts and validation decisions. It does not import candidate files. The [GPU replay instructions](../report/README.md#matched-peg-edits) reexecute the scored programs in isolated workers, using stored model replies. The [separate tests](../../../tests/test_discovery_report.py) reconstruct the native contrast from individual trial assignments.

[Study plan](MECHANISM_PLAN.md) · [Prediction receipt](../../../studies/experiments/results/discovery/peg-paired-predictions.json) · [Parent collection archive](../../../studies/experiments/results/discovery/peg-mechanism.tar.xz) · [Paired archive](../../../studies/experiments/results/discovery/peg-paired.tar.xz) · [Full cost ledger](../../../studies/experiments/results/discovery/costs.csv) · [Development paper](../report/development.pdf)
