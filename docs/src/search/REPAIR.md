# Which function should change after a failed placement?

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

A robot can hold an object securely and still be unable to insert it. The [repair rule](../../../src/search/repair/rules.py) tests whether the observed grasp would put a finger through the fixture at the intended pose. It can send the next edit back to `grasp` when a different pinch would clear the fixture. The model still writes the code, and every runnable proposal starts from reset.

## Three edit conditions

The table describes the [permissions](../../../src/search/repair/rules.py) used in Step 6. The historical comparison report reproduces A–C. A fourth, randomized condition is available for new searches with a specified probability. Use the [experiment manager](../../studies/experiments/README.md#edit-methods) for new comparisons across all four methods.

| `--condition` | Permission for a mutation |
|---|---|
| `unrestricted` (A) | Change any of the four function bodies. |
| `phase` (B) | Change only the first repeatedly failing phase. |
| `clearance` (C, default) | Apply B, then redirect qualifying placement edits to `grasp`. |

For a given parent, all three get the same code, phase counts, individual trial evidence, alternative offsets and estimated clearances. Only the last instruction and its enforcement differ. The [original progress score](README.md#how-selection-works) still breaks ties on native success. A proposed alternative never earns a reward or a free rollout.

The [parser](../../../src/search/_check.py) checks exactly four functions with the fixed `(obs, mem, tick, cycle)` signature. It disallows top-level helpers, other top-level statements and references to other phases as globals. A restricted response must change exactly one function's syntax tree. The [validator](../../../src/search/program.py) splices that definition into the original source, checks the assembled program again and appends the fixed driver. All other definitions retain their original bytes, including nested helpers. A rejected edit, duplicate or child with errors on every scene consumes its slot. A retry stays anchored to the same parent and permission. A restriction on source cannot prevent a phase from changing downstream behavior through shared memory or through the physical state.

## Failure attribution

The [observer](../../../src/search/repair/tracking.py) uses camera images, calibration, finger positions and speeds, and forward kinematics. These are behavioral labels. They can differ from the function that the driver was executing. A worker also tags each valid action with the phase that produced it. The parent accepts only the expected order, starting at perception and moving forward one phase at a time, with repeats and cycles allowed. This signal is untrusted and cannot change the score. If a failure would target a function that never ran, the last phase reached by the driver takes precedence. The model sees the step counts and the reason `phase_budget_exhausted`.

1. **Perceive.** If the observer can locate the object but the tool never comes within 60 mm, label the failure `perceive`. Distance for the peg is measured to its long axis segment. An unseen pickup is inconclusive. A poor motion command can also cause a missed approach.
2. **Grasp.** Require closure within 46 mm of the pickup, a gap above 7 mm, at least 7 mm of closure and consecutive width changes below 2.5 mm. Use two steady ticks in ManiSkill, plus agreement within 7 mm of peg thickness for the peg. ToolHang requires six ticks, a 15–50 mm gap and finger speeds below 12 mm/s. A retained lift requires a visible object rise of 25 mm. A missing view during a plausible lift is inconclusive.
3. **Transport.** Sample retention every five control ticks. Require at least two accepted observations, 45 mm of travel and arrival near the target. For the peg, the tip must reach within 75 mm transversely and between 65 mm before and 160 mm past the mouth. The kit center, frame tip or large ring must come within 70 mm of its target. A lost hold before arrival counts as a transport failure.
4. **Place.** A failed task after arrival counts as a placement failure. A change of more than 6 mm or 5° in the estimated hold, collapsing fingers or missing final support prevents a clearance vote. Opening at the goal ends the hold. Native success takes precedence. Runtime faults are recorded separately.

On release after an occlusion, the observer can still recognize a peg tip at the opening. It needs a visible orange patch of at least 20 points spanning at least 20 mm, within 30 mm of the front plane and 50 mm of the opening axis, both at the preceding sample and at release. This supports arrival only. If those checks fail and the pose is missing, the release is inconclusive.

Each configuration contributes at most one first failure. Select the earliest phase with at least two first failures. If no phase qualifies, B and C both permit a general change. For C, redirect only if placement was selected and **at least two configurations and a strict majority of all placement failures** support changing the grip. Inconclusive clearance checks stay in the denominator.

### Visible geometry

The worker and observer independently compute [the same RGB-D fits](../../../src/evaluator/vision/) from their own public inputs. The worker sees no contact ledger, simulator poses, state hashes, scene identifiers, diagnostic internals or reference controller. The [helper contract](../../../src/evaluator/prompts.py) describes the estimates. The policy chooses how to use them.

| Object | Measured features and last held pose | Candidate pinch centers |
|---|---|---|
| [Peg](../../../src/search/repair/peg.py) | Fit the two-tone top, vertical face and four sides of a depth gap. Use the center of the mouth as the center of a halfway inserted peg. Test four rolls about its long axis. Refit the visible wrist surface or the rear face during transport. | −0.40, −0.60 and −0.75 times half length along the peg. Positive X points to the orange tip. |
| [Kit piece](../../../src/search/repair/kits.py) | Match the loose outline to measured openings across all yaws. Reject ambiguous identities. Refit the outline around the predicted hold. Test symmetry-equivalent orientations at release with the bottom at the board lip. | Each measured solid cell center, 6 mm above the piece midplane. |
| [Hook frame](../../../src/search/repair/tools.py) | Measure the dark handle and stand rim. Test the seated shaft at four quarter turns. | −18, 0 and +18 mm along the handle. |
| [Wrench](../../../src/search/repair/tools.py) | Identify the larger ring from the visible diameters. Thread it around the measured arm, allowing a half turn about the handle. | −24, 0 and +24 mm along the handle. |

For the two ToolHang stages, the grip transform comes from the pickup fit and joint positions. During the lift, require matching surfaces on the handle and both frame bars or the plane and outline of the larger ring. These checks are weaker than a fresh six-degree-of-freedom fit. The observer switches to the wrench only after frame arrival, hand withdrawal and three consistent hook views six ticks apart. A missing or shifted support invalidates wrench clearance. Visual evidence of seating can still be wrong. Only native joint success scores the episode.

### Clearance and reachability

Let `O` and `H` map the object and tool into table coordinates during transport. The measured grasp is `G = inv(O) @ H`. For a target object pose `T`, the predicted tool pose is `T @ G`. The [clearance check](../../../src/search/repair/clearance.py) compares oriented boxes for the fingers and fixture using all separating axes. It uses four collision boxes per ManiSkill finger and the inner pads for the robosuite gripper. Negative margins indicate intersection. Positive margins lower-bound separation.

- Use 13 uncertainty cases, the nominal pose plus separate ±5 mm translations and ±4° rotations about each table axis through the target center. Test all equivalent orientations in each case. This finite set leaves combined errors untested.
- Require the observed grasp to have a margin **below −3 mm at every pose**. For a replacement, keep the measured tool orientation relative to the object. Both jaw centers must fit the measured span within 4 mm and the pads may penetrate the supporting plane by at most 1 mm at pickup.
- Require **one** replacement offset with clearance **above +3 mm** at some allowed orientation in every case. The pickup and at least one clear endpoint in each case must also admit local IK. A solver failure alone gives no positive evidence. Stop solving after the first certified offset.
- This test assumes rigid transport. It omits the wrist, forearm, paths, friction and contact dynamics. A geometrically blocked final pose can coexist with an earlier alignment error. Always check actual execution.

### Camera housing

The optional `--camera-clearance` switch for development peg repairs adds the Panda camera collision box from `panda_v3.urdf` to the finger boxes. Test all of them at the current and alternative endpoints with the same margins, uncertainty and reachability requirements. This model still omits paths and the rest of the arm. Every method receives the same camera dimensions and advice about synchronizing tool and object measurements. The [manager template](../../../studies/experiments/configs/peg-camera.json) sets `camera_clearance` in the task definition. Published transcripts retain their original finger-only interpretation.

On the [fixed-parent audit](../../studies/experiments/HOUSING.md#what-the-clearance-rule-could-detect), adding the housing identified 22 more individual votes for grasp repair. No program met the strict majority threshold. Endpoint clearance and physical contact during the actual trajectory answer different questions.

### Pre-placement observations

The additional `--placement-entry` option uses the two public views acquired two ticks apart just before the first executed place command. See the [fit requirements](../../studies/experiments/ENTRY.md#planned-comparison). Only already executed phase tags are available. When this mode is active, `stable` and `grasp_mm` describe that local measurement. The `terminal_hold` field reports stability at the end. Failed fits abstain, with no second chance at the terminal frame. Successful executions and earlier failures cannot vote. In a [replay of known variants](../../studies/experiments/ENTRY.md#results), this timing redirected 8/8 fixed-grip programs and 0/8 rear-grip programs.

## Calibration on development scenes

The [calibration audit](../../../benchmarks/repair_audit.py) measures visible fits before comparing them to private evaluator references. The [saved results](../../../benchmarks/repair/calibration.json) include the omitted scene IDs. Each task starts with seed 0.

| Task | Complete reset fits | Largest errors on accepted fits |
|---|---:|---|
| PegInsertionSide | 58/64 | 2.662 mm at pickup and 2.577 mm at the opening. Largest axis error 0.156°. |
| ProceduralKits | 53/64 | 1.282 mm in pickup XY, 0.601 mm in recess XY and 3.385° in symmetry-adjusted yaw. |
| ToolHang | 12/12 | 2.329 mm at the frame grip, 0.888 mm at the wrench grip and 0.541 mm at the stand. Largest handle axis error 1.238°. |

The perturbations cover these observed errors. They provide no guarantee for new scenes. The [simulator tests](../../../tests/test_repair.py) also render displaced pieces and tools and a seated hook with and without its stand. Those staged states are tests only. They are never used as search episodes or as demonstrations.

## Controlled placement failures

The [control program](../../../benchmarks/repair_pilot.py) is handwritten and sensor-only. It is an instrument for checking the rule. No controller code, diagnostic video, movement schedule or trial from these controls enters a search. These eight development scenes were also used to develop the measurements and motion schedule. Results describe calibration on familiar layouts.

All three runs used seeds 0, 1, 2, 3, 17, 23, 42 and 43, the same wrist tilt and timing, and a stop on excessive insertion lag. Each differs from the aligned reference in at most one setting. A positive offset points at the orange end. The [ledger](../../../benchmarks/repair/controls.json) records contacts separately from sensor votes.

| Scene 0 video | Pinch offset as fraction of half length | Lateral error | Native insertions | Finger first | Grasp votes / placement failures | B → C |
|---|---:|---:|---:|---:|---:|---|
| [Forward](../../benchmarks/repair/forward.mp4) | +0.35 | 0 mm | 0/8 | 6/8 | 6/8 | place → grasp |
| [Lateral](../../benchmarks/repair/lateral.mp4) | −0.40 | 25 mm | 0/8 | 0/8 | 0/8 | place → place |
| [Aligned](../../benchmarks/repair/aligned.mp4) | −0.40 | 0 mm | 6/8 | 0/8 | 0/2 | place → place |

The evaluator sampled contacts with the block after each control step, counting impulses above 10⁻⁶. Five forward-grip scenes had both a finger-first contact and a vote to change the grip. On scene 1 the peg touched first despite predicted interference at the full goal. On scene 2 a finger touched first but no alternative passed IK. Scene 23 also lacked an IK certificate. The six votes required 14 endpoint solves each. The two inconclusive cases used three solves each. No alternative was simulated by the rule.

The observer accepted 296 of 300 held-pose measurements. In those accepted measurements the largest translation and rotation errors against the evaluator were 2.108 mm and 0.829°. A separate action replay checked state hashes, scores and the contact ledger on all 24 trials. The controls show that the selector distinguishes these two failure patterns. Their six successful insertions belong to the handwritten reference.

## Reproduce the checks

After [installation](../../DEVELOPMENT.md#install), use fresh output paths and run GPU commands sequentially. The following commands need no API key. Exact checksums and pixel values can depend on the GPU and driver.

```bash
export OPENBLAS_NUM_THREADS=1
uv run --locked python -m pytest -q tests/test_repair.py
uv run --locked python -m pytest -q -m sim tests/test_repair.py
uv run --locked python -m benchmarks.repair_audit \
  --output runs/fit-check.json --reference benchmarks/repair/calibration.json
uv run --locked python -m benchmarks.repair_pilot \
  --output runs/control-check --video-scene 0 --reference benchmarks/repair/controls.json
```

The audit supports `--task` for a single benchmark. The control runner writes per-scene records, optional videos, `summary.json` and separate `timing.json`. Omitting `--reference` skips cross-machine comparison. Replay within the control run still has to pass.

## Matched DeepSeek pilot

The [earlier search](README.md#results-on-development-scenes) failed before a sustained lift on all 48 peg trials. To reach the decision of interest, new searches expose the same calibrated RGB-D helpers to every candidate. This changes the input available to the policy. Progress against the old search cannot be attributed to an edit condition.

The three conditions shared the same two independent `deepseek-flash` replies and **re-executed** their programs on the same eight development resets. Search seed 202601 selected the first program for the sole mutation in each condition. All three used temperature 0.5, thinking disabled, a 4,096-token completion limit, five archive entries and three proposal slots including initialization. The first program lifted the peg on 8/8 layouts, the second on 0/8. Neither inserted it.

### Why the driver counts matter

A preliminary four-slot run revealed a problem. The leading program physically approached the opening on five layouts, yet its 100 steps were split 2 / 58 / 40 / 0 across perception, grasp, transport and placement. Two changes to `place` produced exactly the original action streams. Adding phase tags fixed this attribution error without changing the initial programs or their actions. The three matched runs below started from those two recorded founder replies and used a fresh mutation apiece.

| Condition and transcript | Edit | Charged / run episodes | Native insertions | Input / output tokens | Active / geometry seconds |
|---|---|---:|---:|---:|---:|
| [A. Unrestricted](../../../benchmarks/repair/unrestricted.json) | Changed all four functions | 24 / 24 | 0/24 | 8,261 / 7,827 | 37.92 / 1.85 |
| [B. Phase](../../../benchmarks/repair/phase.json) | Rejected incomplete source | 24 / 16 | 0/16 | 8,265 / 6,350 | 25.06 / 0.97 |
| [C. Clearance](../../../benchmarks/repair/clearance.json) | Changed transport only | 24 / 24 | 0/24 | 8,265 / 8,072 | 40.13 / 1.69 |

All three selected the original first program, which scored **0/8**. A's edit executed 26 placement steps. Its peg tip [reached the mouth on scene 0](../../benchmarks/repair/autonomous.mp4) at step 80, short of native success. B returned prose and a single function. Static rejection used the slot without simulating an invalid program. C reduced transport from 40 to 24 steps, leaving 16 steps for placement. It retained all eight lifts. The two valid edits recovered zero failures and lost zero successes.

**No natural redirection occurred.** B and C both selected transport and their complete edit requests were byte-identical. Their replies differed. Neither this difference nor the six successful reference controls estimates the effect of redirection.

The 64 executions contain [32 distinct program–scene pairs](../../RESULTS.md#matched-autonomous-peg-pilot) because the same two founders ran under every condition. The [next study](../../PROTOCOL.md#step-7-feasibility) measures how often independent searches produce eligible parents before testing both edits on each frozen parent. Keep validation and test configurations sealed during that work.

### Costs and replay audit

Each row charges the two shared founder replies to the condition. Active time includes rerunning them on an RTX 3060 Ti and making one new request per condition. It excludes time paused, earlier founder generation, replay and checks. The preliminary run took 74.05 active seconds and used four calls, 26,267 tokens and 32 simulator episodes. Each of the final three runs then used one more live call. Across both stages this work used **seven distinct requests, 48,899 tokens and 96 search episodes**. The totals exclude controls, calibration, staged tests and verification. None of the matched trials qualified for alternative IK.

A separate replay exposed a second attribution error. A's controller retained the peg through step 91 on scene 0 even though the wrist lost a full pose fit. The original observer classified the subsequent opening as a lost hold. The partial-view release check above now recognizes arrival without granting a clearance vote. It reclassified six of A's releases as arrivals and one of C's as uncertain. The saved transcripts use the rechecked terminal evidence. The two founder decisions, every edit prompt, accepted action, state hash, native result and ranking were verified against the live records. No revised terminal diagnosis was sent to the model.

Both runnable edits reached the placement region in 6/8 trials. All twelve lacked evidence of stable transport through placement. Nine had incomplete views and three showed possible slip. A view of the tip alone is insufficient to reconstruct the gripper-to-object transform.

### Replay all three conditions without a key

The [comparison file](../../../benchmarks/repair/comparison.json) combines the original live timings with the final audited evidence. The [report command](../../../benchmarks/repair_report.py) verifies the same founder replies, sensor reset hashes, decision records and budgets across conditions. It reconstructs metrics from episode files and compares all results except run-specific timing and live API activity. Its private milestone counts are for analysis only.

```bash
export OPENBLAS_NUM_THREADS=1
for arm in unrestricted phase clearance
do
  uv run --locked python -m search reproduce "benchmarks/repair/$arm.json" \
    --output "runs/check-$arm" --stop-after 2
  uv run --locked python -m search resume "runs/check-$arm"
  uv run --locked python -m search replay "runs/check-$arm"
  uv run --locked python -m search export "runs/check-$arm" \
    --output "runs/check-$arm.json"
  cmp "benchmarks/repair/$arm.json" "runs/check-$arm.json"
done
uv run --locked python -m benchmarks.repair_report \
  runs/check-unrestricted runs/check-phase runs/check-clearance \
  --output runs/check-comparison.json --reference benchmarks/repair/comparison.json
uv run --locked python -m evaluator replay runs/check-unrestricted/slots/0003/0.json \
  --video runs/check-unrestricted/arrival.mp4
```

The [CPU tests](../../../tests/test_repair.py) can also reconstruct the original requests and verify edit permissions, signatures, budgets and selection without rendering. Run `uv run --locked python -m pytest -q -k 'paired_transcripts or control_ledger'`.

### Start new matched edits with DeepSeek

These commands reuse the published founders and make **up to three billed requests** via the local [key file](../../../.env.example). They do not use the other recorded model replies. Use fresh paths.

```bash
export OPENBLAS_NUM_THREADS=1
for arm in unrestricted phase clearance
do
  uv run --locked python -m search run --condition "$arm" \
    --task PegInsertionSide-v1 --scenes 0 1 2 3 17 23 42 43 \
    --search-seed 202601 --slots 3 --founders-from benchmarks/repair/clearance.json \
    --output "runs/new-$arm"
done
uv run --locked python -m benchmarks.repair_report \
  runs/new-unrestricted runs/new-phase runs/new-clearance \
  --output runs/new-comparison.json
```

For a new initial population, omit `--founders-from` in the first condition and [export the completed transcript](README.md#start-a-billed-search) for the other two. Share the task, split, scene order, seed, founder count, archive size, generation settings and slot budget. The [journal](../../../src/search/logs.py) binds the initial replies to their request hashes and checks program identity, status and action/outcome digests on re-execution. It recomputes all measurements. Rejection does not replace the next independent founder with a repair.

`checkpoint.json` distinguishes charged scene slots, actual simulator calls, tokens attributed to the condition, fresh live replies and their tokens, geometry time, diagnostic IK calls, restricted and redirected proposals, rejected proposals, recovered failures and lost successes. Recovered and lost counts compare each evaluated child with its immutable parent on the same scenes. The portable transcript skips private measurements and nondeterministic evaluation time.
