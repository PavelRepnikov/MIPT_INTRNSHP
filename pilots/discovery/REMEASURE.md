# Does the program obtain a target after the first image?

We wrote this follow-up after the pilot, the [reset audit](SENSOR_CHECK.md) and inspection of both selected kit programs. We already know that 19 of the 128 kit test starts lacked a matching recess estimate at reset. One succeeded under the archive selection on index 117. Both workers stopped on index 96, where an independent observer found no target in either recorded trajectory. We also know about the two discrepancies in stopping time in the separate [controller check](CLOSED_LOOP.md). The following measurement is exploratory. The original task scores and model history stay sealed.

## Evidence

Include both primary programs on **all 19** such starts, one observation per saved trajectory. Replay recorded commands and check the exact states and outcomes. In a separate isolated worker, add two measurements to an otherwise unchanged copy of each selected program.

1. Mark the source line returning every action from `act`.
2. Record calls to `robot.landmarks(obs, 'piece')`, distinguishing a piece pose from an estimate of the matching recess. Count a pose or target only when the corresponding field has a value.

Compare each observed camera call with an independent evaluation on the same public input. Keep telemetry only for complete command matches, including every saved command before a worker exit. A missing or divergent reply, invalid packet, unexpected call pattern or disagreement with the independent measurement leaves the corresponding telemetry unverified. Report the exclusions. None of the observers can command the robot. They see only the ordinary robot observations.

## Interpretation

Count the first action with an estimated target after an initial call without one. Check whether each preceding action came from the open-hand waiting return and whether the action on that first new estimate came from the initial approach return. Those lines are 89 and 129 for `kits-local-10.1`, 77 and 104 for `kits-prefix-04.0`. Compare the two programs on each layout. Report later lifts and native completion separately. Do not equate an available estimate with correct geometry.

Illustrate **both** selected programs on indices 117 and 96. Include both films even when the observer cannot reproduce every action. Use one-based numbering for the return that issued a command. Its input is the previous video frame and its effect is visible on the numbered frame.

The source guards determine when these particular programs can leave their waiting branch. This check can show a renewed measurement and a transition preceding a success. It cannot isolate the benefit of remeasurement over another algorithm, show that raising the hand caused the estimate, establish peer transfer or identify why a worker stopped.
