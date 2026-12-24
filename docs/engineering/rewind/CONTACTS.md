# What touches the fixture during the selected movement?

**Exploratory replay, 19 December 2026 UTC.** We designed this check after inspecting all registered outcomes. It cannot change the selected movement, the robot's inputs or any score. The comparison is descriptive. Contact at the end of a failed trajectory can be a consequence of continuing to push.

## Why look at the camera?

On the held-back panel, P14 succeeded on none of 21 warnings and P15 on 18 of 19. We chose this contrasting pair after seeing the results. They had 12 warnings on the same layouts. For the videos we take the first shared warning in the registered layout order where the outcomes differ, scene 2124171405. Inspection of this pair showed the wrist camera assembly touching the fixture on the P14 failure. The [earlier clearance work](../../src/search/REPAIR.md#camera-housing) modeled this part of the Panda.

## Measurements

Repeat the recorded actions of movement 22 on all 40 development stalls and all 515 fresh warnings, including wins and misses. Require every replayed action and physical state to match the archived execution. Sample the force between the fixture and the wrist camera link, and separately between the fixture and the peg, after each command. Use the norm of the net contact force from the final physics substep. This samples 20 times per second while physics runs at 100 Hz. Forces are in newtons. Between-sample contacts can be missed. The robot never observes these measurements.

Count an episode with sustained camera contact if the sampled camera force exceeds 1 N at **each of the final five commands**, all after the switch. Repeat the count with 0 N and 10 N thresholds. Also report any sample above 1 N after switching. Keep successful and unsuccessful endings separate. Report the two assessment groups separately from development. A failed trial with no such signal could have a different obstruction or a short contact.

As a public measurement of the hold, subtract the tool center's axial coordinate from the fitted tip's axial coordinate at the warning. Both come from the same existing observer in the estimated opening frame. The difference measures how far the tip projects ahead of the tool in millimeters. It cannot by itself identify what stopped the arm. No controller is chosen or tuned using these records.
