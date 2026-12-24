# Does the assembly stay together?

This is an exploratory physical check, added after observing two training successes on the fourth layout in `assembly-transfer-09`. It precedes validation and the first test episode. The [registered benchmark and search](PROTOCOL.md) remain unchanged. No output of this check reaches the language model or selection.

## Why look beyond the first success?

The [preserved MimicGen D2 predicate](../../../src/evaluator/mimicgen/d2.py) requires a released first piece within 20 mm of the base in the horizontal plane. The second piece must be released and within 20 mm of the first horizontally. Its center must be 80 mm above the base center with a tolerance of 20 mm. The three inequalities are strict. A release here means that the gripper's native grasp check is false. Orientation and the first piece's height have no separate thresholds. The evaluator stops on the first successful control step.

## Intervention and accounting

After closing the test, take every **distinct successful recorded D2 episode** across training, validation and test. A single record selected by several test pools gets one replay. Include every such episode regardless of the controller's other results. Replay the original actions with the original reset and require exact states, native outcome and event times. Replaying a recorded action cannot change the action or win a new trial.

Continue the terminal MuJoCo dynamics with the robot excluded from contacts. Keep all three objects, the table, gravity and object velocities. Run 500 physics steps of 2 ms with no policy calls and no further robot commands. Evaluate the original goal geometry every 25 steps, giving 20 checks over one second. Robot contact with either part is unavailable by construction. Check that the modified scene produces no robot contacts.

Report the number of episodes that still pass at one second and the number that pass every sampled check. Include the 20 individual indicators and the first sampled loss. Report the two horizontal distances, the signed error in second-piece height, the first piece's center height above the tabletop and the angle between the normals of the fin and slot, ignoring a sign reversal. The latter uses both objects' local X axes and ranges from 0 to 90 degrees. Report these measures at native success and after one second. Apply no extra geometric threshold.

A robot disappearing at the terminal instant is an artificial test for unsupported motion. This does not model withdrawal, a physical load or long-term stability. A moving piece may settle correctly. Passing the geometry checks does not prove correct engagement. The original task score, the outcome of this one-second check and the effect of access to peer programs answer different questions. Count all replays and additional physics steps separately from search and test assignments.
