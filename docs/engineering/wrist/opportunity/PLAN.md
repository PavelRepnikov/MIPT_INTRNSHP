# Would the coding agent ever see a useful warning?

**Exploratory feasibility check, 17 December 2026 UTC.** We have seen the searches, scores and geometric replays. The [movement observer](../progress/PLAN.md) is fixed. Neither its deployment measurements nor the search measurements below have been extracted yet. A warning that is accurate on a selected program might be irrelevant while generating that program. Here we ask when the signal could reach an edit. We do not test another prompt or change search credit.

## Fixed sample

* Take every request restricted to `place`, including retries, in the [pilot](../PROTOCOL.md). Use its original reference program, the immutable anchor. There are 78 phase requests referring to 31 distinct anchors within jobs, and 75 wrist requests referring to 35. Each anchor has eight completed search assignments. A later selection or failure cannot affect inclusion.
* Preserve the 528 original records and 66 panels. Replaying a shared record separately in two arms keeps the measurements attached to their own histories. Use the original search starts, normalized reset, commands and full physical state checks. No generated controller runs again. Use no other panel. Store the observer's public readings separately from the outcomes.
* Give greatest attention to the first placement request in each of the 17 matched pairs that reached one. Its anchor and prior history are shared. Each arm contributes one count per pair. Also describe all placement requests, distinct anchors and searched groups with at least one such request. Repeated references are the same evidence. Distinguish exposure per request from exposure per search. Keep the 23 groups without placement edits visible in the denominator of 40.

## Public information for a possible message

Use the fixed camera-with-fallback calculation in [advance_signal.py](../../../../engineering/wrist/advance_signal.py) without tuning any threshold. Record the first flag anywhere. For the proposed message require the five-command window to begin at or after the public frame immediately before the first executed placement command. Those commands can be revised through the placement function. Keep flags detected during an earlier function separate. Use the recorded phase trace to identify the boundary. An observation can only be used after the five commands.

Report the first qualifying window end in elapsed commands, whether its initial estimate used the camera or the pickup grip and the measured maximum forward tool excursion. Do not equate absence of a warning with progress. Distinguish no placement command, less than five subsequent commands, no qualifying held-tip estimate, no qualifying attempt near the mouth and an attempt with no warning. Do not expose a seed, episode result, private pose, physical event or score in the message.

Build text for informative panels only, with all eight positions in the original order. Check the incremental bytes against the original serialized request limit, including two newlines. Show how often at least two of eight starts give a warning from the same reference parent. This repeats the founder recurrence threshold for a **descriptive** measure. No message goes to the model. There is no estimate of what the agent would generate if it received one.

The [separate comparison on 128 layouts](../progress/PLAN.md) checks agreement with physical movement on selected programs. It does not establish accuracy on these eight shared search starts. The diagnostic here concerns availability only.

## Clarification before running the observer

The phase log reveals that an early placement command may be followed by a new cycle. Among 528 anchor records, 26 had no placement command, 282 remained in placement from the first such command and 220 later sent a command in another phase. The [driver](../../../../src/search/program.py) cycles back to perception. A window after the first command can therefore span functions. We checked these labels before running the new observer.

Retain the original count for all windows starting at or after the first placement command. For a message about an editable window also require **all five commands to be in placement**. Choose the first such warning, even if an earlier one fell in another function. If no qualifying run of five placement commands exists, label this as a short placement window. This stricter count is the one used for the sample text. No placement statement should describe what happened during grasp or transport in a later cycle.
