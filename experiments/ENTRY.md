# When to measure peg clearance

## Development question

The [contact audit](HOUSING.md#what-the-clearance-rule-could-detect) found 45 camera contacts on 64 fixed-grip executions, yet the terminal check would have left every edit at placement. A collision can spoil the grasp or hide it from the camera. Does measuring a held peg just before placement give the same rule useful evidence?

This is an exploratory diagnostic on the same 128 **search** trajectories from [the grip experiment](configs/peg-housing.json). The outcomes, contact counts and terminal measurements are already known. Use no validation, research or test layouts. Run no new search and request no model responses. Preserve all earlier results.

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
