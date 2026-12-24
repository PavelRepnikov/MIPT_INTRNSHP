# Deviations from the registered study

**14 December 2026.** No deviations at registration. No official observations collected. The added fresh sampling arm, later validation tie rule and allocation are prospective decisions documented in the [protocol](../../PROTOCOL.md#step-9-preregistration).

Append an entry for any change or incident with its UTC date, the original commitment, affected jobs, last completed journal entry, evidence already seen, reason, action taken, Git revision and implications for inference. Preserve the original registration and records. Distinguish an interruption handled under the existing scoring rule from a change of procedure. Label modified analyses or a separately registered replacement study explicitly.

## 14 December 2026 UTC, before collection

At registration `e1b2250` (implementation `07f1e31`), no main-stage journal, provider reply or official outcome existed. This change applies to every group and all three stages. The [preflight](../../PREFLIGHT.md) used the development pilots, a serial rehearsal, timing trials and a concurrent rehearsal. At the time of this decision the last completed official entry was **none**.

The original runner scheduled individual scenes serially in panel order. Its projected 50.85 hours exceeded the available 24-hour window. The [collection adapter](../../src/collection/README.md) committed with this entry schedules at most eight scenes of **one fixed policy** concurrently and commits results in the original order. The exact starting Git revision is recorded in the cohort manifest. Each stage also records the adapter hashes. Group order, model requests, policies, assignments, settings, split, result ordering, selection, scoring and original offline auditor are unchanged. The registered files and initial publication remain intact.

Concurrent rendering can change resource contention, timeout risk, raw sensor rounding and elapsed times. Compare methods under the shared scheduler. Keep the existing timeout and matched-reset tolerances. The supplementary dispatch intent reserves the whole batch. A reserved but missing attempt is never rerun. If an interrupted search discards any already dispatched later trials, count these separately as compute with no score or feedback. A completed batch missing a file halts verification. [Scheduler checks](../../../src/collection/verify.py) supplement the serial audit. All inferences remain exploratory.

## Amendment 1 · 14 December 2026 UTC, 19:32 interruption

At `735ad1b` the first search group stopped during `ProceduralKits-v1/203701/phase`, slot 2. The last durable record was the decision at entry **144**, head `e87dd0e0c0df77c3f7fe59dc4922da1e92aca9b66819b7d64e4aa13a015ec72f`. No reservation was pending. There were 12 attributed proposals, 10 distinct calls, 96 completed scene records and zero validation or test assignments. A copy of the complete prefix was retained.

**Evidence seen.** We checked the shared program, error counts, timing and the difference in the two decisions. The second founder (`09a752e1…`) on scene 2076031182 exited after 153 commands under fresh sampling and 168 under phase evolution. Both had `policy_error` and `CandidateExited`. Both scored zero. The first 153 commands and 154 state hashes were identical. The initial raw frames matched with no rounding. All other seven trajectories in the batch agreed. Policy wall times were 10.05084 and 10.05151 seconds. The [worker CPU cap](../../../src/evaluator/_isolation.py) is 10 seconds. This is consistent with CPU exhaustion. The sandbox does not save the kernel exit cause and measured wall time includes communication. No claim is made that CPU exhaustion is proven.

**Why stop?** The [original consistency check](../../../studies/study/searches.py) required every decision to be identical on shared replies. In this case the two error times changed the behavior digest, length and phase counts. Reopening the exact recorded prefix under that check would stop again. The registered scoring rule independently charges each execution. Replacing either record or trying again would violate that rule.

**Action before resuming.** Commit [Amendment 1](../../../src/collection/amendment.py) together with this entry. Its Git revision is the first commit adding that module. A [source comparison test](../../../tests/test_runtime_amendment.py) checks that the sole changed line in the original loop invokes the following additional audit in place of unconditional rejection. Rebuild the 144-entry prefix read-only and require the identical head. Resume on the same journal without new credit, repeats or changes to inputs, limits, assigned scenes, selection or scores.

- For each differing shared decision, require the same proposal, source, permission, simulator, policy timeout, task, scene, horizon, layout and reset. Require identical action, driver and state prefixes through the shorter trajectory. Other trajectories must match the [replay fingerprint](../../../studies/report/replay.py).
- Permit an earlier stop only on `policy_timeout` or `policy_error` with `CandidateExited` and at least 9 seconds of recorded policy wall time (90% of the CPU cap). The tolerance allows startup CPU time before the measured callback. On equal lengths require different terminal outcomes or error types. Disagreement in normal executions still stops collection.
- Apply symmetrically to every method and later group. Preserve each arm's actual events, reward and feedback. Keep subsequent histories separate when decision bytes differ. Initial founder replies remain shared. Report the affected pairs, scores and frequency of runtime errors separately. A difference in failure length can affect later parents even with two zero scores. The study is now **amended exploratory evidence**.

The original registration, code and diagnostic records are unchanged. Use [the amended commands](../../src/collection/README.md#original-collection-commands) throughout, including offline audit and analysis. The unamended auditor rejects this original pair by design. Downstream gates, scoring and statistics still use the published implementations. Exact replay of a resource-limited trace can fail even under identical inputs.

## 14 December 2026 UTC, 19:36 graphics interruption

At `e85c5af`, Vulkan reported `ErrorDeviceLost` while rendering slot 6 of `ProceduralKits-v1/203701/phase`. The kernel reported an NVIDIA Xid 69. The [driver guidance](https://docs.nvidia.com/deploy/xid-errors/latest/analyzing-xid-catalog.html) calls for restarting the application. We retained the original driver, hardware, simulator, settings and eight-worker allocation. The cause of the device error is unknown.

The last completed entry was 183, head `ca4067fe02b62c3d426197f1802d637784aed1d9768602cdf1f5ca8759568d38`. The response and source were already durable. Inspection covered scheduler state, the error, scene-file availability and the counts in a recovery check on a copy. No validation or test assignment had run. Seven worker records were durable, with no batch-completion receipt. Recovery used the first six in fixed order. The missing seventh record (180014256) was charged as lost. The eighth record (262055505) counts as discarded compute. The interrupted candidate has no archive entry or score. No attempt is repeated. The copy reached journal entry 191 with one lost attempt and no new provider or simulator access. Resume the same command under the existing interruption rule. This loss can change later decisions for this arm.

## 14 December 2026 UTC, 21:20 graphics interruption

At `0bd2de8`, another NVIDIA Xid 69 affected a child process on `ProceduralKits-v1/203708/fresh`, slot 6. The kernel reported the error at 21:20:26 UTC. As of 21:37 the scene batch was still waiting with no journal progress. Inspection covered kernel and process state, file availability, timestamps, acceptance counts and journal integrity. There had been 80 completed searches and no validation or test assignments. The last completed entry was **8762**, head `f252a14a38e1e224eaaea2c637c7a544333a368b9e1c32934cb431a932a847f8`. We preserved a copy and terminated only the affected process. The resulting worker pool failure closed the coordinator. Reported active time includes about 17 minutes waiting for this batch.

The reply and program were durable, seven worker records existed and the batch had no completion receipt. In assignment order, two records precede the missing third scene (`438312732`) and five follow it. Charge the third as lost, retain the first two, count the five discarded executions separately and exclude the incomplete proposal. A check on a copy with the model and simulator dispatch disabled reached entry 8766 with two cumulative lost trials. Resume on the original journal under the existing interruption rule without repeating any request or layout. The interruption reduces fresh sampling's effective budget on this search. The cause of the recurring graphics error is unknown. We kept the original machine, settings and concurrency and added observation of the kernel error log during collection.

## 14 December 2026 UTC, 21:48 graphics interruption

At `7d7038e` the third NVIDIA Xid 69 caused a Vulkan device loss on `ProceduralKits-v1/203709/unrestricted`, slot 4. The coordinator exited. There were 90 complete searches, no validation or test assignments, and a pending scene reservation at journal entry **9825**, head `2b10e795b7699b7b1c5bdabac1ffd24e7236a7090396f7f3c876aafb626816a5`. Inspection covered the error, execution progress, file list and recovery counts. The reply and source were already stored. This time the fifth scene (`1328379510`) was missing. The first four records are retained and the last three count as discarded compute. Charge the lost scene and the unfinished proposal to A and do not retry either one.

We preserved the original prefix. A check on a copy with dispatch disabled reached entry 9831 with three cumulative lost trials. Resume the same command under the existing rule with the original settings. The three events so far involve different kit scenes. Even if the error is independent of performance, real interruptions can alter subsequent search, feedback or selection.

## 14 December 2026 UTC, 22:41 graphics interruption

At `18a34e5`, a fourth Xid 69 caused a Vulkan device loss during `ProceduralKits-v1/203713/clearance` slot 4 after 140 complete searches. Entry **15066** had head `c1196cee23309eb0e879095c5fee9cbf88381020d983340f8d25b1b1d1492be9` and a pending scene reservation. The coordinator exited. We saved a copy, checked the error, response and program availability, and verified the reservation and staged record digests. No validation or test assignment had run. The same scene as in the previous incident (`1328379510`) was missing in fifth position, leaving four usable and three discarded trials. Resume the same command with the existing interruption rule. Charge the loss to C. Its interrupted proposal cannot enter the archive.

For further occurrences of this error, preserve the cursor and staged files, verify the dispatch and resume the original journal without any replacement attempts. The original implementation, settings and scoring rule remain fixed. Record each incident with the same scope of inspection. Multiple kit interruptions could disproportionately affect this benchmark and the comparisons involving these particular searches.

## 14 December 2026 UTC, 23:04 graphics interruption

At `b67a95a`, NVIDIA Xid 69 affected a worker on `ProceduralKits-v1/203715/phase` slot 4 after 160 completed searches. The cursor was at **17211**, head `758805b7a244790ab6307f9a604a446694a2e19d53b83b64758b0c86d4f2cd3f`, with a pending scene reservation. The reply, source and first seven worker records were durable. The eighth (`262055505`) was missing. No validation or test assignment had run. We checked kernel and process state, recorded times and reservation digests, and preserved a copy. We terminated just the affected process after 48 seconds without further progress and the coordinator exited. Resume the original journal with seven accepted records, one lost trial and no discarded executions in this batch. The proposal is charged to B and excluded from selection. As with other interruptions, later decisions can differ.

## 14 December 2026 UTC, 23:08 graphics interruption

At `26dbcf7` the same B search on `ProceduralKits-v1/203715` was interrupted again at slot 8 by Xid 69. The last completed entry was **17259**, head `487e49cf5fd195ea30769c953887bc4fff73df74963bb8d3de98758f6776903e`, with a pending scene reservation. The reply and source were durable. The sixth record (`254112316`) was missing. Retain the first five and count the last two as discarded compute. We preserved a copy and checked kernel, process and journal status and staged digests before stopping the hung worker. No validation or test assignment had run. We resumed with the original settings and no retry credit. The two interruptions reduce opportunities in this single search. The sensitivity analysis counts it as one affected search.

## 15 December 2026 UTC, 00:30 graphics interruption

At `727d424`, Xid 69 affected a worker in `ProceduralKits-v1/203721/phase` slot 4 after 225 complete searches. Entry **24118** had head `66b4c2b9fc5052c8dbc3a19bdd1b0826b70f886cc76ab500e6e2d919adabc063` and a pending reservation. We preserved a copy and inspected kernel messages, the worker state, staged digests and the dispatch order. No validation or test assignment had run. The seventh scene (`180014256`) was missing. The response, source and six earlier scenes are durable. Discard the eighth scene, charge the loss to B and resume the original journal after terminating the stalled process.

Among these first seven graphics errors, six came within the first five kit batches after switching task or restarting the process. This retrospective pattern is a reason to stress-test repeated scene construction and backend changes on development inputs. It does not establish a renderer bug or independence from the programs. No collection setting or score was changed.

## 15 December 2026 UTC, 01:09 graphics interruption

At `0b3f734`, the coordinator stopped with a Vulkan device loss and Xid 69 during `ProceduralKits-v1/203724/random` slot 4 after 255 complete searches. Entry **27393** had head `a2a520db85ead2f78b4e82e0f9b32cdd945f8fecbbb77d8219ab3e70b5585cd3` and a pending reservation. A copy was saved. The error, process state, dispatch order and digests showed that the response, program and all worker records except the fourth (`2076031182`) were durable. Keep the three usable records, charge the loss to D and count four discarded executions. Resume on the original journal without replacing the interrupted proposal. No validation or test assignment had run. All five methods have now lost at least one kit proposal.

## 15 December 2026 UTC, 01:14 graphics interruption

At `99f6923`, a second Xid 69 affected `ProceduralKits-v1/203724/random` at slot 9. There were 255 complete searches, a pending reservation at entry **27440** with head `674fb2b6d8498051991140bf04d1bab5692594b403129adebe2b214e845421e3` and no validation or test assignments. We inspected kernel and process state, cursor, dispatch order and record digests, saved a copy, and terminated the stalled worker after about two minutes. The reply and source were durable. Keep the four records preceding the missing fifth (`1328379510`), charge that trial to D and count three later records as discarded. Resume on the original journal without replacing the lost proposal. These two losses affect one search in the sensitivity analysis.

## 15 December 2026 UTC, 01:30 graphics interruption

At `8dabc32`, the tenth Xid 69 affected a child process on `ProceduralKits-v1/203725/fresh` slot 4 after 265 complete searches. We inspected kernel and process state, dispatch and record digests, and preserved the pending reservation at entry **28307** with head `e1aa3af584f46dfc3ac90729c4f973fcbf542da8c6b88772798537f4d9e9a5b8`. The response and source were durable. Keep five records, charge the missing sixth (`254112316`) to E and count two later executions as discarded. No validation or test assignment had run. We stopped only the stalled worker after 45 seconds with no journal progress, and the coordinator closed. Resume the same command with the original budget and no replacement attempt.

## 15 December 2026 UTC, 01:55 graphics interruption

At `f05e7a4` an Xid 69 affected the third founder of `ProceduralKits-v1/203726/phase` after 275 complete searches. We preserved a copy of the pending reservation at entry **29394**, head `90e867a7f0246c62c525e9738e2968b1a3a04605e31fe50aa25d69f32b16257f`. We inspected kernel and process state, dispatch order and record digests. The response and source were durable. Keep two records and charge the missing third (`438312732`) to B. The last five count as discarded. We terminated only the affected worker after 44 seconds without progress and the coordinator stopped. No validation or test assignment had run. Resume without replacement. Other methods can still receive the same founder reply and run the original assigned trials. Only the incomplete evaluation is excluded from B's archive.

## 15 December 2026 UTC, 02:21 graphics interruption

At `1fc4bbe`, Vulkan reported device loss with Xid 69 during `ProceduralKits-v1/203728/clearance` slot 5. The coordinator exited after 295 complete searches, before any validation or test assignment. Entry **31498** had head `628a0ca3393c24f2662e20b84045543f26cd7131c6d0464b98ebeaa70706019b` and a pending reservation. We inspected kernel and process state, dispatch order and record digests and saved a copy. The response and source were durable. Keep the four records preceding the missing fifth (`1328379510`), charge it to C and count three later records as discarded. Resume without replacement. This interruption can affect C's first checkpoint as well as later decisions.

## 15 December 2026 UTC, 02:26 graphics interruption

At `2d698f3` a second Xid 69 affected `ProceduralKits-v1/203728/clearance` at slot 9. There were 295 complete searches and no validation or test assignments. Entry **31543** had head `60e18bb2935aa4be3cca32454de07e83e95ef1c47152efd6aac224bf58dd8694` and a pending reservation. Inspection covered kernel and process state, dispatch order and record digests. The same scene (`1328379510`) was missing in fifth position. The reply and source were durable. Keep four trials, charge one to C and discard the last three. We saved a copy before terminating the stalled worker after 45 seconds with no progress. Resume from the original journal without replacing the lost attempt.

## 15 December 2026 UTC, 02:31 graphics interruption

The search resumed at `45854e0`. At `6ea5c1d`, NVIDIA Xid 69 affected a child on `ProceduralKits-v1/203728/random` slot 4 after 296 complete searches. We inspected kernel and process state, dispatch order and record digests and saved a copy at entry **31591**, head `8ce4ee94034a497b1a80c4c9bd5fa18d727adeee3c464e2172d03fe83a2db204`, with a pending reservation. The reply and source were durable. Keep five trials, charge the missing sixth (`254112316`) to D and discard the final two. The coordinator stopped when we terminated the stalled worker after about 44 seconds. No validation or test assignment had run. Resume without replacement. This is the second affected method in kit repetition 28.

## 15 December 2026 UTC, 04:07 validation interruption

The search sealed at 03:11 with 3,250 charged proposals, 1,690 live requests, 1,560 shared replies, 22,253 recorded episodes, 14 lost attempts and 37 discarded executions. The amended audit checked 72 runtime differences. The [supplementary choices](../../../studies/report/ranking/choices.json) were published at `cd7a6ac` before validation. We inspected the sealed search failures, source lines and summary counts by method when designing the [development frame check](../report/REPRODUCTION.md#can-two-development-frames-warn-about-an-execution-failure).

At `0ba1a15`, the first validation Xid 69 caused a Vulkan device loss on `ProceduralKits-v1/203710/unrestricted` checkpoint 5, batch 0. The process exited after 106 complete jobs. We preserved a copy at entry **4346**, head `a1b7f06f8058327c2798224660d1b02fde82061d92fca42a81d7823b9551c40a`, with a pending reservation. Inspection covered kernel and process state, timings, dispatch order and record digests. No validation outcomes were examined for this decision. The selection receipt did not exist and test had not started. Resume on the original journal. Keep all seven available records including those after the missing sixth (`1716333237`). Charge that single layout as a loss to A without a retry. The other checkpoint is unaffected. A lost validation win could affect the choice of test source.

## 15 December 2026 UTC, 04:27 validation interruption

At `9f1490c` Xid 69 affected a child on `ProceduralKits-v1/203713/clearance` checkpoint 10, batch 0, after 140 complete validation jobs. We preserved a copy at entry **5760**, head `359999837dcf7066d1855f94797baa4866c37cfcabf924b3d021e1851a97e869`, with a pending reservation. Inspection covered kernel and process state, timings, dispatch order and record digests. No validation outcomes were examined. No selection receipt or test panel existed. We stopped only the stalled worker after about 45 seconds. Resume on the original journal. Keep the first seven records and score the missing eighth (`793144115`) as a loss to C. This search also lost an earlier proposal. No replacement is allowed for either interruption.

## 15 December 2026 UTC, 05:06 validation interruption

At `6d6e144` a Vulkan device loss and Xid 69 ended the process after 236 completed validation jobs. The pending reservation at entry **9676**, head `7ecd7937a7bcd24d9a1aae4e2c04844cf084aabc211bb6b7a85574d23b8410d6`, covered `ProceduralKits-v1/203722/phase` checkpoint 5, batch 0. We inspected kernel and process state, timings, dispatch order and record digests and saved a copy. We did not examine validation outcomes. Selection and test were still pending. Keep seven available records, score the missing seventh (`629833300`) as a loss to B and resume the original journal without replacing the lost trial.

## 15 December 2026 UTC, 05:10 validation interruption

At `696cb73` a further Vulkan device loss and Xid 69 occurred at `ProceduralKits-v1/203722/clearance` checkpoint 5, batch 0. The process exited after 237 complete validation jobs. We preserved a copy at entry **9717**, head `db92cdc2ec419874e30e66957a1dbd671d0ef4006dec40d0ecba89b7f97518a0`, with a pending reservation. Inspection covered kernel and process state, timings, dispatch order and record digests. No validation outcomes were examined and neither selection nor test had started. Keep all seven records and score the missing second (`928551924`) as a loss to C. Resume the original journal without replacing the trial. B and C both lost one trial at this checkpoint on different layouts.

## 15 December 2026 UTC, 05:19 validation interruption

At `7d34cd3` Xid 69 affected a child on `ProceduralKits-v1/203724/random` checkpoint 5, batch 16, after 255 complete validation jobs. We preserved a copy at entry **10471**, head `38062afadae76b3a4997c8e864cfe10712925b6a35182042dad560ec608aacd2`, with a pending reservation. Inspection covered kernel and process state, timings, dispatch order and record digests. No validation outcomes were examined. We stopped only the stalled worker after about 45 seconds. Keep all three available records in this four-scene batch and score the missing second (`1769975974`) as a loss to D. Resume the original journal without replacing the trial.

References to pending selection in the validation incident log mean the joint selection receipt for publication. The runner automatically applies the tie rule when each job completes. No joint receipt had been written and no test assignment had run.

## 15 December 2026 UTC, 05:24 validation interruption

At `ec26011` two workers reported Xid 69 one second apart at `ProceduralKits-v1/203724/fresh` checkpoint 5, batch 0, after 256 complete validation jobs. We saved a copy at entry **10496**, head `dc97a8428558c07751d0b67c93cfe47264bbb41753a5d58f6c31b31d390b9f52`, with a pending reservation. Inspection covered kernel and process state, timings, dispatch order and record digests. No validation outcomes were examined. No joint selection receipt existed or test assignment had run. We stopped only the stalled worker after about 45 seconds. Keep six records and score the missing third (`1269860886`) and fifth (`197576179`) as losses to E. Resume from the original journal without replacing either trial. We count one incomplete batch and two lost validation assignments.

## 15 December 2026 UTC, 05:47 validation interruption

At `8e11f9f` a Vulkan device loss and Xid 69 ended the process after 295 completed validation jobs. The pending reservation at entry **12115**, head `b6f4b52e54011bedc22d71bbdc03741886e43d83ab054e4ce1ee621b61ff7e33`, covered `ProceduralKits-v1/203728/clearance` checkpoint 10, batch 0. We inspected kernel and process state, timings, dispatch order and record digests and saved a copy. We did not examine validation outcomes. The joint selection receipt and test panel were still pending. Keep seven records, score the missing second (`928551924`) as a loss to C and resume the original journal without replacing the trial.

## 15 December 2026 UTC, 06:46 test interruption

Validation sealed at 06:02 with 12,992 recorded episodes and eight losses across seven incomplete batches. We reconstructed all 325 selections and committed the [receipt](../../../studies/study/selection.json) at `b15aa01` before launching the test stage. The [development command warnings](../report/FRAMES.md) were saved separately at `23dab72`. The 175 kit detections were observed on search data. No test outcomes informed that check.

At `e1a838a` Xid 69 affected a child on `ProceduralKits-v1/203703/fresh` batch 24 after 30 complete test jobs. The pending reservation was at entry **3054**, head `1d1fb29ae6cf6c6d35b0d47fefe0ed40a2e189d8787e586ca824b3f5be192f94`. We inspected kernel and process state, timings, dispatch order and record digests, checked the selection receipt and saved a copy. We did not examine test outcomes. We stopped only the stalled worker after about 44 seconds. Keep seven records and score the missing third (`1169170892`) as a loss to E. Resume the original journal without replacing the trial. A lost test record can affect only its own assignment.

## 15 December 2026 UTC, 08:14 test interruption

At `fc99ea0` Xid 69 affected a child on `ProceduralKits-v1/203711/random` batch 24 after 115 complete test jobs. We preserved a copy at entry **11639**, head `0804a12d07b226975f99450b0c7088bfaa21223149d221b2a3af6cf508219aec`, with a pending reservation. Inspection covered kernel and process state, timings, dispatch order, record digests and the unchanged selection receipt. We did not examine test outcomes. We stopped only the stalled worker after about 44 seconds. The missing third scene (`1169170892`) is the same as in the first test interruption. Keep seven records, charge that trial to D as a loss and resume without replacement. The [separate backup study](../report/routing/README.md) was designed from search failures, the selection receipt and the earlier command warnings.

## 15 December 2026 UTC, 08:19 test interruption

At `9a1e089` another Xid 69 caused a Vulkan device loss in `ProceduralKits-v1/203711/random` at batch 48. The process exited with 115 complete jobs. We preserved a copy at entry **11663**, head `dd28bd0bbaebb08ffe3276a4747929196c9c736d97dfde923c109d5bf6fc5079`, with a pending reservation. Inspection covered kernel and process state, timings, dispatch order, record digests and the unchanged selection receipt. We did not examine test outcomes. Keep all seven available records in this batch and charge the missing second (`1775076389`) to D as a loss. The earlier partial batch in this job has already been charged. Resume on the original journal without replacing either lost trial.

## 15 December 2026 UTC, 09:09 test interruption

At `574b23d` Xid 69 affected a child on `ProceduralKits-v1/203715/phase` batch 16 after 160 completed jobs. We preserved a copy at entry **16176**, head `c88803a30e974d3fd746b528a2178ee9b7b7cdfa89bdc635cb1cae10851c5a68`, with a pending reservation. Inspection covered kernel and process state, timings, dispatch order, record digests and the unchanged selection receipt. We did not examine test outcomes. We stopped only the stalled worker after about 45 seconds. Keep seven records, charge the missing fifth (`1020380872`) to B as a loss and resume without replacement. This search had also lost two proposals.

## 15 December 2026 UTC, 09:13 test interruption

At `f71c1fb` Xid 69 affected a child on `ProceduralKits-v1/203715/phase` batch 40 after 160 completed jobs. We preserved a copy at entry **16200**, head `1086c2a471d1a69437a051a3ceef74e5fd68dbc1e99e795d3926fffa00ee86ec`, with a pending reservation. Inspection covered kernel and process state, timings, dispatch order, record digests and the unchanged selection receipt. We did not examine test outcomes. We stopped only the stalled worker after about 44 seconds. Keep seven records in the current batch, charge the missing second (`1558089466`) to B as a loss and resume without replacement. This is the second test interruption for this source in this job. Batch 16 was already charged.

## 15 December 2026 UTC, 09:18 test interruption

At `e4177b5` Xid 69 affected a child on `ProceduralKits-v1/203715/phase` batch 72 after 160 completed jobs. We preserved a copy at entry **16232**, head `dfbcf69e62d528430b8392b17ac5ce3abf796a4a6663e55e98014552b5bc07fa`, with a pending reservation. Inspection covered kernel and process state, timings, dispatch order, record digests and the unchanged selection receipt. We did not examine test outcomes. We stopped only the stalled worker after about 45 seconds. Keep seven records in the current batch, charge the missing second (`1206945369`) to B as a loss and resume without replacement. This makes three lost assignments for this job, at batch offsets 16, 40 and 72. Its denominator remains 100.

## 15 December 2026 UTC, 09:23 test interruption

At `8e45c43` Xid 69 affected a child on `ProceduralKits-v1/203715/unrestricted` batch 8 after 161 completed jobs. We preserved a copy at entry **16269**, head `94661947403896965d71572eba49aebaba61555eb22c3a28b10ede8a1d254538`, with a pending reservation. Inspection covered kernel and process state, timings, dispatch order, record digests and the unchanged selection receipt. We did not examine test outcomes. We stopped only the stalled worker after about 45 seconds. Keep the first seven records, charge the missing eighth (`1822150089`) to A as a loss and resume without replacement. This interruption affects the same kit repetition as the previous three.

## 15 December 2026 UTC, 09:29 test interruption

At `15ff9b8` Xid 69 affected a child on `ProceduralKits-v1/203715/unrestricted` batch 40 after 161 completed jobs. We preserved a copy at entry **16301**, head `e0532391714872f9c3fa9371e473bd07376ac29d094a633c2fc9318515bd8032`, with a pending reservation. Inspection covered kernel and process state, timings, dispatch order, record digests and the unchanged selection receipt. We did not examine test outcomes. We stopped only the stalled worker after about 45 seconds. Charge the missing first trial (`690722345`) to A as a loss. Keep the seven subsequent records and resume without replacement. Batch 8 was already charged.

## 15 December 2026 UTC, 09:34 test interruption

At `70a997a` a Vulkan device loss and Xid 69 ended the process during `ProceduralKits-v1/203715/unrestricted` batch 64 after 161 complete test jobs. The pending reservation was at entry **16325**, head `58ebc5fd3337050ed11865d7528602b9f1b66bc41738bc5aaebea63992f29acd`. We inspected kernel and process state, timings, dispatch order and record digests, confirmed the original selection receipt and saved a copy. We did not examine test outcomes. Keep seven records, charge the missing fourth (`817326133`) to A as a loss and resume without a replacement. Three batches for A and three for B have been affected in this matched repetition. Each lost assignment retains its original weight.

## 15 December 2026 UTC, 10:44 test interruption

At `4f5fa54` Xid 69 affected a child on `ProceduralKits-v1/203722/unrestricted` batch 24 after 235 completed jobs. We preserved a copy at entry **23759**, head `ac9c3c695d6912a0cf7f2655ab3a0bd77934b687fc6a87cd48c5ce083805fdd9`, with a pending reservation. Inspection covered kernel and process state, timings, dispatch order, record digests and the unchanged selection receipt. We did not examine test outcomes. We stopped only the stalled worker after about 44 seconds. Keep seven records, charge the missing fifth (`911894532`) to A as a loss and resume without replacement. This is the first test interruption in this repetition.

## 15 December 2026 UTC, 17:51 supplementary leader comparison interruption

At `6fc8c2d` the registered scores and all three main seals were complete. This incident concerns only the [separate development ranking comparison](../report/ranking/README.md). An NVIDIA Xid 69 affected a child in the first batch of `ProceduralKits-v1/203701/fresh` slot 7, after 21 of 61 program panels. We saved a copy at entry **420**, head `9aa5af8f9f196398734a98b5b1f1f03c1e6504b4b673ef00d5e0aeed2e6639b8`, with a pending reservation. We checked kernel and process status, timing, dispatch order and record digests before stopping only the stalled worker after about 45 seconds. Keep seven results. Charge the sixth layout (`12`) as a loss to the original leader with no replacement. Resume the same development journal. This can favor the alternative in one comparison and has no effect on main scores.

## 15 December 2026 UTC, 17:53 supplementary leader comparison interruption

At `3f9101c` another Xid 69 affected a child in the first batch of `ProceduralKits-v1/203701/phase` slot 4 after 23 of 61 panels. The development journal was at entry **460**, head `13e74d7137fb3ef619d761f7da4ab41449c78b5aade5df37052ff1f4e5514c55`, with a pending reservation. We verified the kernel report, process status, dispatch order and record digests, saved a copy and stopped only the stalled worker after about 55 seconds. Resume the same journal with seven records and one loss for the missing second layout (`69`). As in the previous incident this affects the original leader in kit repetition 1, now in B. No replacement or change to the completed study.

## 15 December 2026 UTC, 17:54 supplementary leader comparison interruption

At `6ddd333` the third Xid 69 during the development ranking comparison interrupted the batch starting at offset 8 of `ProceduralKits-v1/203702/fresh` slot 3 after 24 complete panels. A separate post hoc peg plan was committed at `163659a` during the stall. It changes no active pilot code. We saved a copy at entry **488**, head `c1c5ec8c01dc1055d99e3b47994cc3c6831f22a6117a0c2e4c519463a6ed6bdb`, checked the kernel report, process state, times and record digests and stopped only the stalled worker after about 44 seconds. Keep the last seven results and charge the first layout (`117`) as a loss to the alternative leader. Resume without replacement. This interruption can favor the original rule in one comparison.

## 15 December 2026 UTC, 18:32 supplementary peg measurement interruption

At `328c072` a graphics error (NVIDIA Xid 69) on a child worker interrupted the fifth batch of the first program in the [separate measurement experiment](../report/refit/README.md). The development journal stopped at entry **32**, head `5766c5e48eb4317e799fb22f2af0b8bcfb81e1600716c12c94927919c32d02ec`, with a pending reservation. We checked kernel and process identity, the dispatch, the seven record digests and the unchanged cursor, saved a copy and stopped only the stalled worker after about 75 seconds. Preserve all seven completions. Charge the first layout (`37`) as a loss without replacement and continue the same ledger. The affected program is slot 5 of `PegInsertionSide-v1/202722/fresh`. All four conditions use the same source here, so this loss affects their absolute rates equally and contributes zero within-program difference. No registered score changes.
