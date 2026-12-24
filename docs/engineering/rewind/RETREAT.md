# Does the backward target contribute to the selected movement?

**Supplemental comparison, 19 December 2026 UTC.** We specified this check after examining [the development search](selection.json), while the [registered assessment](PLAN.md) was running, before examining its outcomes. The ten development wins for movement 22 all initially moved farther from the goal. The search varied several settings at once. This comparison asks whether the initial backward target contributes when everything else stays fixed. We predict fewer wins without it on the ten held-back programs.

## One change

Keep the [selected movement](../../../engineering/rewind/motion.py) exactly as chosen except for `shift`. Set that initial axial target displacement to **0 mm** instead of −34.25728 mm. Keep the six-command first phase, the camera estimate, the alignment and centering adjustments, all offsets, the grip and the subsequent forward drive. The tool can still move along the axis because of the correction about the tip, joint limits and the physics. This isolates a commanded target. It does not impose zero physical travel.

Compile the modified setting into the [same sandbox program](../../../engineering/rewind/deploy.py) as the [live verification](FORWARD.md). Run from reset with normal public observations. Require matching actions, physical states and tip positions through the original warning. Keep the original deadline. Record the native outcome and count any controller error after the warning as a failure. A prefix discrepancy invalidates the comparison and must be investigated. Preserve every result. Do not select or modify any movement using this check.

## Fixed comparisons

* Repeat the 40 development stalls once each with the modified setting. Count successes and both directions of changed outcome against the selected setting. This comparison reuses the data that motivated the question.
* On the original 64 assessment layouts for all 20 programs, execute the modified setting on **every** start with a qualifying warning, regardless of the ultimate outcome. A start without a warning retains its original outcome for both settings. Compute the difference in success as movement 22 minus the zero-shift version. Report counts, paired gains and losses, percentage points and paired 95% layout intervals separately for the ten held-back programs and the ten development programs. Use the same [layout bootstrap](../../../engineering/rewind/scoring.py) as the registered assessment.
* As a check on what the robot actually did, report the median change in the evaluator's private tip coordinate along the opening axis over the first six commands after the warning for each setting. Positive means advance. If an episode ended earlier use its terminal position and disclose the count. Keep the diagnostic out of the controller.

These results describe one setting on these starts. They add no independent layouts to the original study. They cannot establish that retreat is necessary in general. Account for the extra simulator work separately. The comparison uses no new language-model requests.
