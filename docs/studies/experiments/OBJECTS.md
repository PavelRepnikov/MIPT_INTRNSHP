# Step 7 on kits and the two assembly tasks

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

## Plan before sampling

Can an independent coding agent get to the point where a placement edit is warranted? The [peg studies](FEASIBILITY.md) cannot determine that for another task. Run [object-discovery](../../../studies/experiments/configs/object-discovery.json) once in the manager's planned order, using only development scenes. Count the tasks separately. Never transfer an intervention rate across tasks.

| Task | First operation | Private intermediate milestone | Clearance comparison |
|---|---|---|---|
| ProceduralKits | Lift the loose piece | `aligned` requires the correct planar location and yaw | Available when the outline fit supports a pose |
| Three Piece Assembly D2 | Lift the insert | `first_piece_assembled` checks proximity to the ring center and release | Unavailable. Report the first operation and joint success only |
| ToolHang | Lift the frame | `assembled` checks frame assembly in the stand | Available for the frame and wrench when the observer can locate them |

A milestone counts once if it ever occurs in a trial. It can be lost before the end. On each task report **native success** separately. D2 has a permissive [upstream score](../../benchmarks/ASSEMBLY.md#what-runs-here). For D2 also count first-part grasps using the simulator's two-pad test. All private checks are post-hoc diagnostics. Only public feedback reaches the model.

### Sampling

Use three independent searches per task (801, 802, 803). Repeat the seed numbers across tasks to rotate the same three instructions. Model responses remain independent. DeepSeek Flash uses temperature 0.5, thinking disabled and a 4,096-token response limit. Use two new initial programs and four more slots per search. The [instructions](../../../src/search/population.py) cover balanced, off-center and agent-chosen grips, wrist orientation and allocation of time. Each occurs twice per task. The [prompt](../../../src/search/model.py) asks the model to check frames and missing views. No sample program, trajectory, tailored motion script or manual correction is given.

Use the default progress ranking after native score, two distinct elites, phase-only editing and single-function replacements. A rejected or repeated proposal consumes its full assignment. Count retries separately from fresh mutations and count a repeated parent each time it is chosen for a fresh mutation. Keep every search in the denominator, even when the archive is empty.

- Search on layouts 0, 1, 17 and 23. Inspect the leader after proposals 3 and 6 on 4 and 5. Break validation ties by the earlier checkpoint. Score that selection once on 8 and 9.
- Reserve 12–15 and 60–63 outside these panels for possible paired scoring. The sixteen kit layouts have sixteen distinct board IDs, including the reserved ones.
- Per task allocate 72 search, 12 validation and 6 research episodes, 18 requests and 73,728 output tokens. The full cap is 270 assignments, 54 requests and 221,184 output tokens. Stop after the scheduled searches. Follow the [manager's interruption rules](README.md) if needed. The earlier [D2 probe](../../benchmarks/ASSEMBLY.md#autonomous-integration-trial) was a separate integration test.

For kits and ToolHang apply the original [decision and voting rules](FEASIBILITY_PLAN.md#analysis-fixed-before-sampling). Estimate D's probability from flags per eligible fresh decision only when the denominator is positive. For Step 8 require at least one distinct first parent in each group on that task, and a separately committed plan before collecting a new cohort. D2 has no eligible clearance comparison. An unavailable check carries no evidence of a clear path.

These pilots use smaller scene batches and fewer proposals than the peg studies. Comparing their raw rates would conflate difficulty, model responses, horizon, search budget and observer performance.

```bash
uv run --locked python -m experiments plan experiments/configs/object-discovery.json
```

## Results

The [archived searches](../../../studies/experiments/results/discovery/object-discovery.tar.xz) ran at `fabd507`. Each task had 18 requests and 72 search assignments. A rejected proposal used four assignments in each task. Counts below cover **search only**, including the four ToolHang episodes that ended in a policy error. A placement call comes from the program, arrival from sensor evidence, and grasp, lift and stage from the private evaluator. Stage means planar alignment on kits, first placement on D2 and assembly of the frame on ToolHang.

| Task | Executed | First object grasped | Lifted | Stage | Called `place` | Arrival | Placement edits / fresh decisions | Native wins |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ProceduralKits | 68 | 43 | 41 | 13 | 68 | 8 | 0/12 | 0 |
| Three Piece Assembly D2 | 68 | 8 | 4 | 2 | 64 | 4 | 1/12 | 0 |
| ToolHang | 68 | 0 | 0 | 0 | 56 | 0 | 0/11 | 0 |

Neither task with a clearance model supplied an eligible decision. There were no first parents to compare or to use for calibration on those tasks. A placement edit on D2 tests the phase-only operator. Only [the peg procedure](FEASIBILITY.md#fifth-pilot-result) met the [entry requirement for Step 8](MECHANISM_PLAN.md). All model proposals, including rejections and the retry, are available in the [search dashboard](results/discovery/searches.html) and the [journal](../../../studies/experiments/results/discovery/object-discovery.tar.xz).

### ProceduralKits

All 68 executed search trials called placement code. The observer registered arrival in eight, all in search 802. The simulator measured a lift in 41 trials, the correct planar location in 30, and alignment in both location and yaw in 13. At no action did the piece also meet the native height test. One rejected founder in search 801 referred to the undefined name `norm` and used four assignments.

All twelve fresh decisions targeted earlier functions. Search 801 requested four transport edits and the other two searches requested eight grasp edits. In search 802, proposals 3 and 5 each had two grasp and two placement failures. The earlier repeated failure takes priority. Proposal 6 had three placement failures and one grasp failure but occupied the **last slot**. It was never selected for mutation. The result is zero eligible decisions. The rate for D is undefined.

Alignment and diagnosis measure different events. Of the 13 aligned trials, the observer classified six first failures as transport, four as grasp and two as placement. One was uncertain. In 801 the piece could reach the correct planar alignment even though the observer reported a lost hold. This discrepancy warrants checking temporal tracking before interpreting the absence of opportunities as a lack of placement failures.

### Three Piece Assembly D2

Only search 801 reached the insert with the tool, on 12 of its 20 executed trials. All eight two-pad grasps, four insert lifts and two first-part placements in the entire search sample came from this one search. The other two searches each executed 24 trials. One rejected founder in 801 used the undefined name `valid`. The 17 runnable programs used all 1,000 actions on each of four scenes.

- **Autonomous progress.** Founder 2 in 801 could lift the cap on all four layouts, despite never lifting the insert. Proposal 5 changed only `grasp`. On layout 23 it lifted the insert on step 93, met the first placement predicate on step 236 and lifted the cap on step 367. [Watch the verified execution](results/discovery/assembly-801-5-23.mp4). Proposal 6 changed only `place` and repeated the first placement at step 246 on the same layout. These two observations come from a single lineage on one configuration. The [native D2 score](../../benchmarks/ASSEMBLY.md#what-runs-here) requires simultaneous completion. The cap tipped onto its side during the recorded execution. Neither program solved the task.
- **Failure attribution.** In 802 the second founder set the tool's local +Z to point upward during top-down pickup. The [tool convention](../../../src/evaluator/prompts.py) defines +Z toward the fingertips. All four later requests were restricted to `perceive` and preserved the orientation code inside `grasp`. The lowest observed tool heights across the 24 trials ranged from 173 to 215 mm above the table. The sensor monitor labeled all 24 as perception failures. The same label occurred in all 24 trials of 803. This is a plausible case where the permission prevented the relevant repair. We did not hand-correct the programs to test that explanation.
- **Scope.** The first part's position and release checks allow some imperfect fits. Count the two events as milestones. Overall there were 64 trials with placement commands and four observer arrivals. One decision called for a placement edit. There is no validated clearance intervention on D2.

**Validation.** In 801, checkpoints 3 and 6 nominated proposals 2 and 5 respectively. Proposal 5 met the first placement predicate on both validation layouts at step 236. The check failed on layout 5 at step 241 and passed again at 242. A [replay of all four cases](../../benchmarks/ASSEMBLY.md#did-the-insert-fit-inside-the-ring) found that the foot fit inside the opening and stayed below the rim only on [validation layout 4](results/discovery/assembly-801-5-4.mp4), from step 239 to the end. The full assembly score was zero for both programs, so the earlier checkpoint won. Proposal 2 grasped the insert without lifting it on both research layouts. The tie-break discarded an improvement in an intermediate event. That event was private and unavailable to the optimizer.

### ToolHang

All three searches stalled at pickup. Across 68 recorded search trials, 30 diagnoses reported missing the pickup region and 34 reported a failure to retain a lift. The remaining four trials, from the second founder of search 803, hit a `ValueError` after 93 actions. Its retry completed on all four layouts. The last response in 801 hit the generation limit, which consumed four assignments. The eleven fresh mutations comprised six perception edits and five grasp edits.

On the 34 diagnosed grasp failures the nearest tool position was still 26–49 mm above the [visually estimated handle](../../../src/evaluator/vision/tools.py), with a median of 38 mm. The public observer measures proximity relative to that handle. The evaluator's separate proximity check uses the frame body origin. No trial registered a two-pad frame grasp, frame lift, assembly or loss of assembly. Sixteen passed close to the wrench. The driver called `place` on 56 trials, but the observer never recorded arrival with the frame. There were no eligible parents, and both the rate for D and completion conditional on prior assembly are undefined.

### Selection, scoring and cost

No search, validation or research episode solved a task. On every task search consumed 72 assignments, validation 12 and research 6. Both validation checkpoints scored zero in each of the nine searches. The earlier leader always won. The three selected proposal numbers in each row correspond to seeds 801, 802 and 803. Stage counts in the last columns use the same definitions as the search table.

| Task | Selected proposals | Validation stage | Research stage | Research wins | All actions | Input tokens | Output tokens |
|---|---|---:|---:|---:|---:|---:|---:|
| ProceduralKits | 2, 3, 1 | 2/12 | 3/6 | 0/6 | 17,200 | 62,142 | 20,740 |
| Three Piece Assembly D2 | 2, 2, 1 | 2/12 | 0/6 | 0/6 | 86,000 | 66,293 | 23,173 |
| ToolHang | 3, 3, 3 | 0/12 | 0/6 | 0/6 | 82,372 | 64,882 | 28,061 |

The [ledger](../../../studies/experiments/results/discovery/costs.csv) includes 54 live requests, 193,317 input tokens and 71,974 generated tokens. All replies were saved. The [journal audit](../report/README.md#autonomous-discovery-journals) verified 258 completed episodes of 270 assigned, 185,572 actions and 185,830 state hashes. The study consumed 2,653.3 s of active wall time, including 30.3 s of observer work. There were no diagnostic IK calls. Video rendering and verification replays have no search credit.

### Examine the failures

These videos were selected after scoring. Each action stream was replayed from reset with matching state hashes. The [episode table](../../../studies/experiments/results/discovery/episodes.csv) gives every recorded milestone and the [benchmark instructions](../../benchmarks/ASSEMBLY.md#first-placement-in-autonomous-search) reproduce the D2 search example from its source.

| Task | Search, proposal, scene | What to check |
|---|---|---|
| [Kits](results/discovery/kits-802-3-23.mp4) | 802, 3, 23 | A private lift on action 29 and planar alignment on 55 coexist with a sensor diagnosis of no retained lift. |
| [D2](results/discovery/assembly-801-5-5.mp4) | 801, 5, 5 in validation | The first-piece check becomes true at 11.80 s, false at 12.05 s and true again at 12.10 s. |
| [ToolHang](results/discovery/toolhang-802-3-17.mp4) | 802, 3, 17 | The tool comes within 60 mm of the wrench on action 289 without ever grasping the frame. |

To repeat these three action replays, use an empty output directory. No API key is needed.

```bash
uv run --locked python -m report.evidence verify experiments/results/discovery/object-discovery.tar.xz --extract runs/check-objects
uv run --locked python -m evaluator replay runs/check-objects/searches/ProceduralKits-v1/802/phase/slots/0003/23.json --video runs/kits-802-3-23.mp4
uv run --locked python -m evaluator replay runs/check-objects/panels/ThreePieceAssembly_D2/801/phase/6/5.json --video runs/assembly-801-5-5.mp4
uv run --locked python -m evaluator replay runs/check-objects/searches/ToolHang/802/phase/slots/0003/17.json --video runs/toolhang-802-3-17.mp4
```
