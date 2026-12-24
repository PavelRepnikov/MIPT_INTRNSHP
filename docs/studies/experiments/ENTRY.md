# When to measure peg clearance

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

## Development question

The [contact audit](HOUSING.md#what-the-clearance-rule-could-detect) found 45 camera contacts on 64 fixed-grip executions, yet the terminal check would have left every edit at placement. A collision can spoil the grasp or hide it from the camera. Does measuring a held peg just before placement give the same rule useful evidence?

This is an exploratory diagnostic on the same 128 **search** trajectories from [the grip experiment](../../../studies/experiments/configs/peg-housing.json). The outcomes, contact counts and terminal measurements are already known. Use no validation, research or test layouts. Run no new search and request no model responses. Preserve all earlier results.

## Planned comparison

Replay all eight paired variants on their eight search layouts. Check that the physical state hashes, actions, successes, phase labels and failure assignments are unchanged. Compare the terminal camera-aware test with an entry test on identical observations. Expose a driver phase tag only after its action has executed.

For the entry check, use the public observation immediately before the first executed placement command and the one two ticks earlier. Both must follow transport commands. Require the following evidence.

- The observer already verified a lift, at least two held-object fits and 45 mm of travel. The gripper has stayed closed. At both snapshots its opening must be within 7 mm of the measured hold width.
- Use the existing wrist fit with the pickup-to-tool transform for the crop. Require both views to show the tip in the approach region, up to 65 mm short of the near face with radial error below 75 mm. Abstain if either fit is missing or the tip has reached the face.
- Over this short interval allow at most 6 mm or 5° of change in the measured object-to-tool transform. This tests local stability. It permits settling earlier in transport.
- Test the later measured transform against the same camera and finger boxes, uncertainty cases, replacement grasps and inverse kinematics limits. No fallback to a terminal vote. Never use contact times or subsequent images to choose the entry frames.

Only a failed trial whose first failure is placement may vote. Keep every such trial in the denominator. The earliest repeated failure still determines the default phase. A parent needs at least two votes and a strict majority of its placement failures for a grasp edit.

## Decision and reporting

Report votes and proposed edit permissions for **every** variant. The primary check is whether at least one of the eight fixed-grip programs would redirect while none of the eight programs using the rear housing grip would. Retain the null result if this fails. Also show abstentions, extra solver calls and the overlap with recorded camera contacts. The private contact ledger is an after-the-fact diagnostic.

The grid was designed by hand and the eight parent programs share one generated ancestor and the same layouts. Redirecting a permission does not guarantee a good mutation. A fresh search pilot is still required to estimate how often a model would reach these decisions.

## Results

**Measuring at entry changed all eight fixed-grip recommendations from placement to grasp.** All eight rear-grip recommendations stayed at placement. The plan was committed at `f29ac14` before running the [entry observer](../../../src/search/repair/tracking.py) at `1c2f892`. All 128 trajectories reproduced the original state hashes, actions, outcomes and terminal measurements. On trials with recorded fixture contact, the earliest contact was five ticks after the start of placement.

| Slot | Fixed failures | Fixed votes, terminal → entry | Rear grip failures | Rear grip votes, terminal → entry |
|---:|---:|---:|---:|---:|
| 1 | 8 | 0 → 5 | 7 | 0 → 0 |
| 2 | 8 | 1 → 5 | 7 | 0 → 0 |
| 3 | 8 | 4 → 5 | 8 | 0 → 0 |
| 4 | 8 | 3 → 5 | 8 | 0 → 0 |
| 5 | 8 | 4 → 5 | 2 | 0 → 0 |
| 6 | 8 | 3 → 5 | 2 | 0 → 0 |
| 7 | 8 | 4 → 5 | 5 | 0 → 0 |
| 8 | 8 | 3 → 5 | 6 | 0 → 0 |

All 64 [fixed-grip failures](../../../studies/experiments/results/peg-housing-fixed.json) yielded two stable pre-placement fits. Forty produced a grasp vote, including all 22 terminal votes. In 29 of those 40 the camera actually touched the fixture. The remaining 24 failed the robust blockage requirement. The entry calculation used 560 alternative IK calls, up from 308 at the end. On the [rear-grip failures](../../../studies/experiments/results/peg-housing-housing.json), 41 holds had no robust blockage and four had insufficient visibility. All 19 successful executions were excluded. The rear grip needed no alternative IK solves.

The **same five layouts** (0, 2, 3, 23 and 42) supplied the votes for each fixed-grip program. One fewer vote would leave the edit at placement. This is a result on eight shared layouts with substantial dependence between programs. It does not estimate an autonomous flag rate, the quality of alternative grasps, or the causal effect of following the recommendation.

## Reproduction and use

The [reproduction commands](HOUSING.md#reproduce-the-checks) now check both timings against the extended reference files. Removing the entry fields recovers every original measurement. The `--compare-clearance` option still computes just the terminal comparison. The `--placement-entry` audit includes both.

For a new development search, enable `camera_clearance` and `placement_entry` together. Only the entry check determines votes in this mode. The unmodified terminal hold classification stays in the public evidence for interpretation. The [first independent pilot](FEASIBILITY.md#first-pilot) used the [entry configuration](../../../studies/experiments/configs/peg-entry.json) and the same budget as the [terminal template](../../../studies/experiments/configs/peg-camera.json).

```bash
uv run --locked python -m experiments plan experiments/configs/peg-entry.json
```
