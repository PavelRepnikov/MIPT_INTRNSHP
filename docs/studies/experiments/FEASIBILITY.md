# Step 7 · Can autonomous searches supply parents for paired edits?

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

[Interactive searches](results/discovery/searches.html) · [Per-search counts](../../../studies/experiments/results/discovery/searches.csv) · [Per-proposal progress](../../../studies/experiments/results/discovery/curves.csv) · [Trial details](../../../studies/experiments/results/discovery/episodes.csv) · [Sampling and stopping](FEASIBILITY_PLAN.md)

**Decision.** The fifth version supplied both kinds of first parent. Use its search procedure for [24 new independent searches](MECHANISM_PLAN.md). No pilot program enters the paired experiment. The [other three tasks](OBJECTS.md) have separate results.

**Step 7 totals.** Thirty peg searches and nine searches across the three other tasks used 354 fresh requests. The 99 founder requests were followed by 218 new mutation decisions and 37 retries. The evaluator executed 323 distinct programs. None solved a hard task in the 2,377 completed search episodes, 276 validation episodes or 138 research episodes. All 31 rejected replies and the [interrupted batch](#interruption-and-costs) remain in the assignment counts.

The [cost ledger](../../../studies/experiments/results/discovery/costs.csv) gives **3,030 assignments, 2,792 simulator attempts and 2,791 completed episodes** for these studies. They recorded 422,987 actions, 1,559,738 input tokens and 439,878 generated tokens in at least 7,071.5 s of active time. The ledger also lists the [earlier integration probe](../../benchmarks/ASSEMBLY.md#autonomous-integration-trial) separately. We aggregate costs and keep the scientific comparisons within each version and task.

The [sampling plan](FEASIBILITY_PLAN.md) defines an opportunity as a fresh mutation where the phase-only rule B selects `place`. A flagged opportunity is one for which geometry-aware rule C would choose `grasp` instead. B controls the experiments. C is observed on the same evidence. A failed trial with a vote is only one part of a decision.

| Sampling version | Eligible / fresh decisions | Flags / eligible | First flagged | First unflagged | No parent |
|---|---:|---:|---:|---:|---:|
| [Complete program](#first-pilot) | 0/17 | Undefined | 0 | 0 | 3 |
| [Single function](#second-pilot-result) | 0/23 | Undefined | 0 | 0 | 3 |
| [Pose timing](#third-pilot-result) | 3/20 | 3/3 | 1 | 0 | 2 |
| [Arrival ranking](#fourth-pilot-result) | 26/56 | 0/26 | 0 | 5 | 4 |
| [Jaw symmetry](#fifth-pilot-result) | 35/67 | 10/35 | 2 | 6 | 4 |

These are sequential development experiments with fresh founders. The model received new instructions between versions and the fourth version also changed selection. Interpret the differences descriptively. The first-parent counts sum to the number of searches in each version. The rate for D uses repeated eligible decisions within the final version only.

## First pilot

**No eligible parents in 17 fresh mutation decisions.** None of the three independent searches supplied a parent for Step 8. The flag fraction and cost per eligible parent are undefined. In particular, assigning the random baseline a probability of zero would be unjustified.

At commit `b9a7b6c`, `deepseek-flash` generated six new founders and 24 further proposals in [peg-entry](../../../studies/experiments/configs/peg-entry.json). Each search had ten slots. Eight rejected responses cost 64 assignments. All 176 executed search episodes failed. Checkpoints 5 and 10 scored zero on validation and the first checkpoint won every tie. The three selected programs, slots 1, 3 and 5 respectively, scored **0/12** on the research layouts.

| Search seed | Executed / assigned search trials | Lifted | Called `place` | Reached target region | Fresh decisions | Eligible | Flagged | IK calls |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 701 | 64/80 | 59 | 48 | 12 | 6 | 0 | 0 | 102 |
| 702 | 48/80 | 6 | 32 | 0 | 5 | 0 | 0 | 0 |
| 703 | 64/80 | 9 | 32 | 0 | 6 | 0 | 0 | 0 |
| Total | 176/240 | 74 | 112 | 12 | 17 | 0 | 0 | 102 |

Lift is a private evaluator diagnostic. Calls come from the driver. Target arrival comes from the independent sensor observer. None of these counts can substitute for successes. The 17 fresh decisions requested one perception, eleven grasp and five transport edits. The other seven non-founder requests were retries and retain their original permission.

### What prevented branching

- The first founder of search 701 computed an object-to-tool transform using the reset peg and the already raised hand. The closest recorded tip positions were 108–117 mm too high across the eight search layouts. Its high carry score kept it in the archive. A later proposal in the same search could also carry the peg to all eight layouts, so the carry score alone gave little information about aiming.
- In search 701, slots 7 and 8 each reached the target region on six layouts and failed earlier at transport on two. The earlier repeated failure takes priority. Each also had three votes in six placement failures, short of a strict majority. Across the 12 trials, six checks recommended a change, four were inconclusive for inverse kinematics, one lacked a view and one fell outside the approach region. No controller qualified even before parent selection.
- Eight rejected replies comprised three single-function replies when all four were required, three edits that also changed a locked phase and two unchanged proposals. These include retries. The executable proposals in 702 and 703 rarely lifted the peg.

### Cost and verification

The first pilot used 30 requests, 128,697 input tokens and 50,641 output tokens in 393.8 s of active time. The observer used 10.3 s and 102 IK calls. A journal audit counted 212 executed episodes out of 276 assigned, including 24 validation and 12 research episodes, 21,200 actions and 21,412 state hashes. The [archive](../../../studies/experiments/results/discovery/peg-entry.tar.xz) retains every proposal and the reset frames. The small [D2 probe](../../benchmarks/ASSEMBLY.md#autonomous-integration-trial) was a separate integration test.

```bash
uv run --locked python -m report.evidence verify experiments/results/discovery/peg-entry.tar.xz --extract runs/check-entry
uv run --locked python -m experiments parents runs/check-entry
uv run --locked python -m experiments report runs/check-entry
```

The last command regenerates the per-decision, run, checkpoint and episode CSVs. The [journal instructions](../report/README.md#autonomous-discovery-journals) explain how to repeat the search without paying for the same replies.

## Second pilot plan

The first pilot identified a cost of requiring the model to copy locked phases. In [peg-patch](../../../studies/experiments/configs/peg-patch.json) change only the response format for restricted edits. Request a single function, assemble it with the original parent, then [validate the whole program](../../../src/search/program.py). The semantic edit must change exactly the permitted phase. The system preserves the locked code byte for byte. The same format applies to both paired branches if this version qualifies.

Use new independent seeds 710, 711 and 712. The six founder requests are identical in content and order to those in the first pilot, with fresh responses. Use the same three panels, eligibility test, voting thresholds, selection, costs and stopping rule. Reserve at most 30 requests, 122,880 output tokens and 276 assigned episodes. Compare rejected replies, fresh mutations and eligible groups descriptively. A change in the realized founder programs can also affect the outcome. Keep the two sets of decisions separate. The [original gate](FEASIBILITY_PLAN.md#analysis-fixed-before-sampling) still applies.

### Second pilot result

At `16858de` all **23/23 restricted replies** passed, compared with 16/24 in the first pilot. One founder added a forbidden top-level statement and needed an unrestricted repair. The six founder requests matched the earlier pilot, with six different responses. There were 23 fresh decisions, including five perception, sixteen grasp and two transport edits. **None was eligible.** The flag probability and cost per eligible parent again remain undefined.

| Search seed | Executed / assigned search trials | Lifted | Called `place` | Reached target region | Fresh decisions | Eligible | Flagged | IK calls |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 710 | 80/80 | 42 | 72 | 3 | 8 | 0 | 0 | 0 |
| 711 | 72/80 | 30 | 72 | 0 | 7 | 0 | 0 | 0 |
| 712 | 80/80 | 7 | 80 | 0 | 8 | 0 | 0 | 0 |
| Total | 232/240 | 79 | 224 | 3 | 23 | 0 | 0 | 0 |

Two placement failures lacked an entry view and one fell outside the approach region. No stable entry check produced a vote. All 232 search trials, 24 validation trials and 12 research trials failed. Slot 5 won for 710 and 711, and slot 3 for 712. The earlier checkpoint won every tie.

The [verified journal](../../../studies/experiments/results/discovery/peg-patch.tar.xz) records 268 executed episodes out of 276 assigned, 26,800 actions, 126,176 input tokens and 27,590 output tokens for 30 requests in 430.4 s. The observer used 10.7 s. The smaller format generated fewer tokens while more proposals reached simulation. Differences in physical outcomes cannot be attributed to the format alone.

## Third pilot plan

The first two pilots exposed a repeated inconsistency between object and hand observations. In search 710, slot 7 initialized a grasp transform using the raised tool and the original table estimate. Later wrist refits relied on a prediction from that same transform. Search 711, slot 5 also paired a lifted tool with the table estimate. Changing only which function the model returns cannot prevent this mistake.

The [third pilot](../../../studies/experiments/configs/peg-frames.json) changes the prompt to ask the model to check the observation times, transform direction, jaw symmetry, rotation budget and difference between the tip and center. It asks for an explanation of the attachment in a code comment. It supplies no motion plan, numerical grip offsets, action timing or example program.

Use seeds 719, 720 and 721 with fresh model replies. The version is `peg-frames-v3`. Keep the same founder rotation, single-function edits, ten slots per search, sensor helpers, search panels, ranking, eligibility and voting thresholds. The cap remains 30 requests, 122,880 output tokens and 276 assigned episodes. Check physical progress and the first eligible parent in each search under the [same gate](FEASIBILITY_PLAN.md#analysis-fixed-before-sampling). Analyze this version separately.

### Third pilot result

The [third journal](../../../studies/experiments/results/discovery/peg-frames.tar.xz) at `bd56b84` contains **3 eligible decisions out of 20 fresh mutations**. All three flagged. They concerned two sources in one search. The point estimate for D is 3/3 for this pilot. It gives no variation in the random choice. There was one first eligible parent in three searches, at a cost of 30 requests and 276 assigned episodes per first parent. There was no unflagged first parent.

| Seed | Search trials executed / assigned | Lifted | Called `place` | Reached target region | Fresh | Eligible | Flagged | IK calls |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 719 | 72/80 | 72 | 48 | 45 | 8 | 3 | 3 | 455 |
| 720 | 48/80 | 18 | 48 | 0 | 5 | 0 | 0 | 0 |
| 721 | 64/80 | 33 | 64 | 0 | 7 | 0 | 0 | 0 |
| Total | 184/240 | 123 | 160 | 45 | 20 | 3 | 3 | 455 |

In search 719 a transport edit in slot 3 reached the target on all eight layouts. Five votes warranted a grasp edit. B selected that source for placement edits at slots 5 and 9 and its descendant for the edit at slot 8. Across all six candidates with repeated placement failures there were 29 votes, four inconclusive IK checks and 12 trials outside the approach region. Candidate 7 had only three votes in eight failures. It never became a selected parent. Counting it as an independent comparison would also use the same search twice.

The searches made twelve grasp, five transport and three placement decisions. Of 30 replies, seven were rejected. Native successes were zero across 184 search, 24 validation and 12 research episodes. The earlier checkpoint selected slots 2, 3 and 2, respectively. There were 22,000 actions, 137,614 input tokens and 26,337 output tokens in 365.8 s, including 14.1 s in the observer.

## Fourth pilot plan

The first-parent criterion still fails. In search 719 both slot 2 and slot 3 earned 7,200 progress units, the maximum for eight unsuccessful carries. Slot 2 used all 100 actions before calling `place` on every scene. It won both checkpoints by age. There was a similar tie between zero and six observed arrivals in search 701. Retrospective ranking can identify these ties, but cannot predict how a changed search would evolve.

In [peg-arrivals](../../../studies/experiments/configs/peg-arrivals.json) start nine new ten-slot searches at seeds 728–736, with a different order of the same three founder prompts in each rotation. Every search now receives all three prompts. The archive retains two distinct behaviors. After native successes, [rank](../../../src/search/population.py) by the number of trials where the public observer reached `place`, then progress and earlier slot. A call to `place` by itself earns no credit. Ranking ignores votes and private milestones. The original weighting gives the higher ranked of two parents twice the selection probability of the second. This tests the combined sampling procedure. It cannot isolate the effect of archive size, founder count or ranking alone.

Keep the third pilot prompt, single-function format, B decisions, eligibility, clearance thresholds, panel assignments, checkpoints and [gate](FEASIBILITY_PLAN.md#analysis-fixed-before-sampling). The larger sample gives three replications per rotation. Keep all searches even if both kinds of parents appear early. Limit this separate pilot to 90 requests, 368,640 output tokens and 828 assigned episodes. Estimate the intervention rate only from this pilot if it qualifies.

### Fourth pilot result

At `881406e` the [nine searches](../../../studies/experiments/results/discovery/peg-arrivals.tar.xz) produced **26 eligible decisions in 56 fresh mutations, with zero flags**. B requested two perception, 28 grasp and 26 placement edits. There were 27 founders and seven repairs. Five independent searches supplied a first parent. Repeated selections of nine different sources accounted for the 26 opportunities. The empirical D probability of 0/26 gives the same choice as B on every placement. With no flagged parent the comparison cannot proceed from this version.

| Seed | Search trials executed / assigned | Called `place` | Reached placement | Stable entry | Votes | Eligible decisions | First parent |
|---|---:|---:|---:|---:|---:|---:|---:|
| 728 | 80/80 | 72 | 56 | 0 | 0 | 6 | 3 |
| 729 | 64/80 | 40 | 0 | 0 | 0 | 0 | — |
| 730 | 64/80 | 64 | 0 | 0 | 0 | 0 | — |
| 731 | 80/80 | 80 | 27 | 16 | 0 | 0 | — |
| 732 | 56/80 | 48 | 7 | 1 | 0 | 0 | — |
| 733 | 80/80 | 48 | 42 | 24 | 18 | 5 | 5 |
| 734 | 80/80 | 80 | 25 | 20 | 0 | 4 | 3 |
| 735 | 80/80 | 72 | 42 | 0 | 0 | 4 | 6 |
| 736 | 80/80 | 72 | 56 | 48 | 24 | 7 | 3 |
| Total | 664/720 | 576 | 255 | 109 | 42 | 26 | 5 searches |

The 42 votes refer to trials across all evaluated proposals. Of 255 placement failures, 114 fell outside the approach region, 24 had an occluded entry and eight lacked verified transport. The remaining 109 stable checks comprised 42 votes, 36 unobstructed estimates, 17 with no proven alternative and 14 inconclusive IK checks.

- The first eligible parent in each of 733 and 736 had three votes in seven placement failures. A strict majority requires four. Search 734 had four clear checks and an occlusion. Its parent spent 98 actions before `place`.
- All eight failures on each first parent in 728 and 735 had missing evidence at approach. This kind of abstention does not establish that the grasp leaves room.
- In 731 one candidate reached placement five times but failed at grasp three times. The earlier repeated failure has priority.

Across the 664 search trials the simulator recorded 356 lifts and 42 instances where the tip entered the opening. The 42 entries and 42 votes are different measurements. There were **no native successes** in 664 search, 72 validation or 36 research trials. Each earlier checkpoint won on a tie. Four programs failed on every layout and seven invalid replies consumed 56 assignments.

The full cost was 90 requests, 401,380 input tokens, 105,969 output tokens, 772 executions out of 828 assigned, 74,188 actions, 672 IK calls and 1,287.0 s, including 47.7 s in the observer. That is 18 requests and 165.6 assignments per first eligible parent. The conditional angular error described below exceeded 45° on 102 of 136 measured founder failures.

## Fifth pilot plan

The first-parent groups from the third and fourth pilots cannot be combined. Their prompts match, but the founder count, archive and selection differ. Use a new twelve-search pilot to check whether the agent can handle wrist symmetry and task dimensions while keeping the fourth pilot's sampling design fixed.

The [offline calculation](../../../studies/report/discovery.py) recovers the part's axes from RGB-D and the current tool orientation from joints. For a vertical approach to the peg, reversing both transverse tool axes preserves the pinch. For each of the two proper rotations compute the rotation relative to the initial wrist and take the angle from its trace. Across the eight search layouts the smaller turns span 4°–60° and the larger 121°–177°. The limit on the rotation requested by `robot.move` is about 0.075 radians per step. A half turn takes at least 42 such commands before accounting for lag.

- In the third pilot 20 of 22 first-grasp failures with a measured jaw angle in **founder trials** exceeded 45°. This statistic is conditional on the observer reporting an angle. Failed programs and unmeasured holds cannot be assigned a residual.
- Search 733, slot 3 set a tool orientation with determinant −1 and failed on all eight configurations. An unrestricted model repair eventually reached placement. In search 735, slot 6 interpreted half the block depth as half of an already halved peg length. Both errors can occur even if all four phase definitions parse.

In [peg-symmetry](../../../studies/experiments/configs/peg-symmetry.json) change the [prompt](../../../src/search/model.py) to request an explicit runtime comparison of the two equivalent jaw frames, a determinant check and a review of the length convention. The model still selects all grips, actions, durations and code. Neither the measured angles nor any trial-specific answer is in the prompt. No change to the robot helper, monitor, placement entry, clearance calculation, single-function format, ranking or vote threshold.

Use new independent searches 746–757, three founders and ten slots each. Preserve the same prompts across the three rotations except for the new checklist. Preserve panels and stopping rules. Four complete rotations extend coverage of rare first-parent outcomes. Stop at twelve searches even if both groups appear earlier. Reserve 120 requests, 491,520 output tokens and 1,104 assigned episodes. Count the same decision denominators, first parents, native success and conditional angular errors as before. Use the [original gate](FEASIBILITY_PLAN.md#analysis-fixed-before-sampling). Results remain descriptive because new founders are also sampled.

### Fifth pilot result

**Both groups appeared in independent searches.** The twelve [symmetry searches](../../../studies/experiments/results/discovery/peg-symmetry.tar.xz) at `a65c71b` supplied two flagged and six unflagged first parents, all with distinct source hashes. Four searches had no eligible decision. The [entry criterion](FEASIBILITY_PLAN.md#analysis-fixed-before-sampling) is met for a new paired peg cohort. There were **zero native successes** in 917 completed search trials, 96 validation trials and 48 research trials. All twelve searches selected checkpoint 5.

| Seed | Search trials | Lifted | Arrived | Stable failures | Votes | Fresh mutations | Eligible | Flagged | First parent and C's choice |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 746 | 77 | 58 | 40 | 28 | 23 | 7 | 5 | 5 | 1 · grasp |
| 747 | 80 | 74 | 52 | 35 | 17 | 7 | 2 | 0 | 7 · place |
| 748 | 80 | 9 | 8 | 7 | 3 | 0 | 0 | 0 | — |
| 749 | 80 | 80 | 0 | 0 | 0 | 7 | 0 | 0 | — |
| 750 | 80 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — |
| 751 | 80 | 73 | 60 | 52 | 0 | 7 | 7 | 0 | 2 · place |
| 752 | 80 | 61 | 34 | 12 | 0 | 7 | 4 | 0 | 6 · place |
| 753 | 72 | 71 | 51 | 36 | 0 | 7 | 5 | 0 | 5 · place |
| 754 | 80 | 80 | 41 | 14 | 0 | 7 | 6 | 0 | 1 · place |
| 755 | 72 | 66 | 27 | 18 | 2 | 7 | 1 | 0 | 9 · place |
| 756 | 80 | 80 | 56 | 52 | 45 | 7 | 5 | 5 | 5 · grasp |
| 757 | 56 | 34 | 2 | 0 | 0 | 4 | 0 | 0 | — |
| Total | 917 | 686 | 371 | 254 | 90 | 67 | 35 | 10 | 8 of 12 searches |

The table includes all saved search trials. Each search had 80 assignments. The 36 founders were followed by 67 fresh decisions and 17 retries. The decisions requested six grasp edits, 24 transport edits, 35 placement edits and two unrestricted changes. B always retained placement for eligible decisions.

- The fifth pilot alone estimates **p = 10/35 = 28.6%** for the random control under this sampling procedure. Sixteen distinct sources were eligible, three flagged and thirteen unflagged. Repeated selections of these sources count toward the decision rate. Dropping each search in turn changes the estimate to between 16.7% and 35.7%. Using the two flags among eight first parents would answer a different question.
- The flagged first parents in 746 and 756 received 4/7 and 6/8 votes respectively. The unflagged parent in 747 received 2/7. In 755, one vote and six clear estimates occurred on the same parent. The decision needs a strict majority. Among all 371 placement failures, 128 checks found an unobstructed path, 90 supported a change, 26 had inconclusive IK and 10 lacked a clear alternative. The other 117 comprised 68 occluded entries, 46 outside the approach region and three lost holds.
- The driver called `place` on 662 trials. The observer saw placement on 371. The private evaluator detected entry on 72. None completed insertion. In 749 the peg lifted on all 80 trials and never reached the approach region. In 748 and 750 the third founder and seven subsequent repairs each raised a `ValueError` on the approach call to `robot.move` across all eight layouts. They never reached a fresh mutation. Five replies in the pilot were rejected, including four of 68 restricted replies.
- Among founder grasp failures with observed jaw angles, 40 of 82 exceeded 45°, compared with 102 of 136 in the fourth pilot. Differences in the generated programs and in which failures yielded angles complicate any causal interpretation.

### Interruption and costs

The simulator process stopped in search 746, slot 8 on layout 23. The first eligible parent had been chosen at slot 6. The slot 8 decision to mutate parent 1 and the response were both on disk. Resume kept the five earlier trials in that batch, charged all eight assignments, awarded zero credit and excluded the batch from selection. All 120 replies were saved. Removing only this already-issued decision would give 9/34 flagged. Removing search 746 entirely would leave one flagged and six unflagged first parents.

The [cost ledger](../../../studies/experiments/results/discovery/costs.csv) records 1,104 assignments, 1,062 attempts, 1,061 complete episodes, 93,227 actions, 572,554 input tokens and 157,367 output tokens. Active time was at least 1,941.3 s including 82.0 s of observer work and 1,404 IK calls. Per distinct eligible source the cost was 7.5 proposals or 60 search assignments. Per first parent, including all twelve searches, it was 15 requests or 138 assignments across the three panels.

A [separate isolated check](../../../studies/experiments/results/discovery/peg-symmetry-recheck.json) reran that one program on all eight search layouts without model access. The first five matched the stored traces, including actions and state hashes. The other three are additional measurements. All eight reached the 100-action horizon without success. The extra 800 actions and 12.2 s carry no search credit and do not replace the missing evidence. See [what is reproducible](../report/README.md#interrupted-search-evidence).

For planning, [project the first-parent yield](../../../studies/report/discovery.py) from whole searches. The following command includes all four zero-yield searches, reports a sensitivity check that omits each search in turn and does not contact the model.

```bash
uv run --locked python -m report.discovery experiments/results/discovery/peg-symmetry.tar.xz --project 24
```
