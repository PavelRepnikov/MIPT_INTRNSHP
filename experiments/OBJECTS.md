# Step 7 on kits and the two assembly tasks

## Plan before sampling

Can an independent coding agent get to the point where a placement edit is warranted? The [peg studies](FEASIBILITY.md) cannot determine that for another task. Run [object-discovery](configs/object-discovery.json) once in the manager's planned order, using only development scenes. Count the tasks separately. Never transfer an intervention rate across tasks.

| Task | First operation | Private intermediate milestone | Clearance comparison |
|---|---|---|---|
| ProceduralKits | Lift the loose piece | `aligned` requires the correct planar location and yaw | Available when the outline fit supports a pose |
| Three Piece Assembly D2 | Lift the insert | `first_piece_assembled` checks proximity to the ring center and release | Unavailable. Report the first operation and joint success only |
| ToolHang | Lift the frame | `assembled` checks frame assembly in the stand | Available for the frame and wrench when the observer can locate them |

A milestone counts once if it ever occurs in a trial. It can be lost before the end. On each task report **native success** separately. D2 has a permissive [upstream score](../benchmarks/ASSEMBLY.md#what-runs-here). For D2 also count first-part grasps using the simulator's two-pad test. All private checks are post-hoc diagnostics. Only public feedback reaches the model.

### Sampling

Use three independent searches per task (801, 802, 803). Repeat the seed numbers across tasks to rotate the same three instructions. Model responses remain independent. DeepSeek Flash uses temperature 0.5, thinking disabled and a 4,096-token response limit. Use two new initial programs and four more slots per search. The [instructions](../search/population.py) cover balanced, off-center and agent-chosen grips, wrist orientation and allocation of time. Each occurs twice per task. The [prompt](../search/model.py) asks the model to check frames and missing views. No sample program, trajectory, tailored motion script or manual correction is given.

Use the default progress ranking after native score, two distinct elites, phase-only editing and single-function replacements. A rejected or repeated proposal consumes its full assignment. Count retries separately from fresh mutations and count a repeated parent each time it is chosen for a fresh mutation. Keep every search in the denominator, even when the archive is empty.

- Search on layouts 0, 1, 17 and 23. Inspect the leader after proposals 3 and 6 on 4 and 5. Break validation ties by the earlier checkpoint. Score that selection once on 8 and 9.
- Reserve 12–15 and 60–63 outside these panels for possible paired scoring. The sixteen kit layouts have sixteen distinct board IDs, including the reserved ones.
- Per task allocate 72 search, 12 validation and 6 research episodes, 18 requests and 73,728 output tokens. The full cap is 270 assignments, 54 requests and 221,184 output tokens. Stop after the scheduled searches. Follow the [manager's interruption rules](README.md) if needed. The earlier [D2 probe](../benchmarks/ASSEMBLY.md#autonomous-integration-trial) was a separate integration test.

For kits and ToolHang apply the original [decision and voting rules](FEASIBILITY_PLAN.md#analysis-fixed-before-sampling). Estimate D's probability from flags per eligible fresh decision only when the denominator is positive. For Step 8 require at least one distinct first parent in each group on that task, and a separately committed plan before collecting a new cohort. D2 has no eligible clearance comparison. An unavailable check carries no evidence of a clear path.

These pilots use smaller scene batches and fewer proposals than the peg studies. Comparing their raw rates would conflate difficulty, model responses, horizon, search budget and observer performance.

```bash
uv run --locked python -m experiments plan experiments/configs/object-discovery.json
```
