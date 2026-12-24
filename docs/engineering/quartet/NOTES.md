# Collection and verification record

**PegInsertionSide-v1 · 17 December 2026 UTC · `peg-quartets-v1`.** This is a separate development replication of the [allocation proposal](../wrist/planning/README.md). The original multi-task study and camera pilot retain their own selection and assessment records. See the [result](RESULTS.md), [protocol](PROTOCOL.md) and [commands](REPRODUCTION.md).

## Sequence of commitments

| Time, UTC | Decision or event | Evidence |
|---|---|---|
| 05:09:30 | Commit the implementation, questions, analysis and stopping rule | `12c5c2b` · [Protocol](PROTOCOL.md) |
| 05:09:39 | Commit all 159 input hashes, resource limits, group membership and layout IDs | `e89a50c` · [Registration](../../../engineering/quartet/registration.json) |
| 05:09:54–07:37:43 | Generate and execute both branches, sharing only the initial three replies in each pair | [Search archive](../../../engineering/quartet/evidence/search.json) |
| 07:37:59–07:38:48 | Reconstruct the sealed search and dispatch records, then derive 48 decisions | [Allocation](../../../engineering/quartet/allocation.json) |
| 07:39:13 | Commit all choices | `39e075c` |
| 07:39:16–08:01:21 | Audit the preceding stage, then evaluate checkpoint leaders | [Validation archive](../../../engineering/quartet/evidence/validation.json) |
| 08:01:37–08:02:31 | Audit both stages and derive validation winners and probabilities | [Selection](../../../engineering/quartet/selection.json) |
| 08:02:45 | Commit 96 selections and all registered deployment weights | `bc1b44e` |
| 08:02:45–08:03:39 | Derive the separate tie decisions from the same sealed evidence | [Tie decision record](../../../engineering/quartet/ties/decisions.json) |
| 08:04:00 | Commit the exploratory tie decisions | `1b41e4c` |
| 08:04:00–08:48:31 | Launch assessment after the preceding commit, recheck both stages and score all finalists | [Assessment archive](../../../engineering/quartet/evidence/test.json) |
| 08:48:38–08:49:43 | Check the complete record before inspecting results | [Stage and dispatch counts](results/summary.json) |
| 08:53:25 | Commit primary results, diagnostic tables and overlap check | `9dd8553` · [Evidence manifest](../../../engineering/quartet/results/files.json) |
| 08:55:55 | Specify two additional checks after seeing the results | `5ca012a` · [Follow-up](FOLLOWUP.md) |

Times are rounded to the resolution of the collection logs. Some consecutive steps have the same timestamp. The tie file was committed and the working tree verified clean before the assessment command started. The assessment journal depends directly on the registered selection commit. The exploratory tie choice is kept separately. We monitored operations, resource use and errors while collecting data. The [tie plan](ties/PLAN.md), [replication checks](REPLAY.md), [descriptive diagnostics](DIAGNOSTICS.md), [historical calibration](calibration/README.md) and overlap test were added during generation, before reviewing current outcomes.

The start-to-finish collection window was 3 h 38 min 37 s. Every command completed on its first live run. No pending reservations remained. No lost attempt, provider substitution, execution restart, duplicate request for a charged slot or missing usage count was recorded. The [rehearsal](REPRODUCTION.md#rehearse-on-archived-development-replies) used archived replies and its own journal with a deliberate pause after two proposals. Its 360 completed episodes are excluded from all study totals.

## Computation

The [machine record](../../../engineering/quartet/registration.json) specifies an Intel Core i9-12900KF, NVIDIA RTX 3060 Ti, driver 620.85.02 and Python 3.12.13. The existing isolated evaluator used up to eight workers. Each selected program had access to the same calibrated RGB-D views, joint information and public helpers. It could issue up to 100 commands. Private state served only verification and evaluation. DeepSeek Flash generated programs at temperature 0.5 with thinking disabled, up to 4,096 generated tokens and 65,536 bytes per request body.

| Stage | Assigned | Executed | Commands | Native wins | Confirmed batches | Active hours |
|---|---:|---:|---:|---:|---:|---:|
| Search | 7,680 | 6,376 | 615,638 | 30 | 797 | 2.463 |
| Validation | 3,840 | 3,840 | 381,532 | 25 | 576 | 0.356 |
| Assessment | 8,256 | 8,256 | 820,404 | 30 | 1,056 | 0.729 |
| **Total** | **19,776** | **18,472** | **1,817,574** | **85** | **2,429** | **3.548** |

Active hours come from the stage timers. The longer collection window includes transitions, read-only checks and decision commits. The counts cover all branches, including identical source programs and repeated checkpoint winners. The independent physical checks below have separate costs.

**The 960 proposal slots include 144 second uses of the three shared replies.** The 816 model requests used 3,263,403 input and 1,850,717 output tokens. Logged request time totaled 6,777.43 seconds, included in the search time. The body data totaled 12,717,066 bytes. Charging shared replies to both branches gives 3,546,603 attributed input and 2,287,264 attributed output tokens. Monetary cost depends on the applicable billing and cache terms. We report provider usage directly.

| Four searches and one deployment | Attributed input | Attributed output | Mean executed search episodes |
|---|---:|---:|---:|
| Founder rule | 155,099 | 95,126 | 266.67 |
| Matched random | 152,188 | 94,518 | 263.33 |
| Always fresh | 78,669 | 123,323 | 248.67 |
| Always edit | 216,882 | 67,283 | 282.67 |

These [costs](results/summary.json) average the four searches that enter each competition before choosing by validation. They include every loser and integrate over allocations. Each method charges 40 proposal slots, 320 search and 160 validation positions before one program is assessed.

### Rejected and failed proposals

* Across all [slots](../../../engineering/quartet/results/slots.csv), 774 were eligible, 158 invalid, 23 failed at execution and five were duplicates. The invalid and duplicate slots account for all 1,304 unattempted positions, each retained at its original cost. A failed program can still consume eight physical executions.
* Of 480 distinct calls for complete programs, **95 (19.8%) hit the length limit**. All 95 were invalid. They consumed 389,120 output tokens, 21.0% of actual generated tokens. No repair or mutation was cut off. These counts use provider requests once.
* In the [repair table](../../../engineering/quartet/diagnostics/repairs.csv), 19/25 first repairs were eligible, 3/5 second repairs and 1/7 deeper repairs. The last two categories supplied no selected ancestor. One first repair won twice on assessment. These conditional counts do not measure the effect of replacing a repair with a fresh proposal.

## Separation and reconstruction

All 114 physical layouts were distinct and none coincided with any of 729 earlier archived peg layouts. We compared [hashes](../../../engineering/quartet/overlap.json) of the physical geometry and poses, separately from seed IDs. The 685 live replies with assembled code produced 681 distinct sources and 680 distinct syntax trees. No complete source or syntax identity occurred in two different groups. None of the 681 sources matched any of the 1,287 distinct assembled peg sources from the original study and pilot. Similar strategies can still recur.

The three [archive manifests](../../../engineering/quartet/evidence/) cover 45,799 files including dispatch records, replies, checkpoints, reset frames and action histories. The archives match the local journals byte for byte. The [independent calculator](../../../engineering/quartet/check.py) recomputes all public choices, checkpoint leaders, assignment probabilities, expected success and uncertainty from the [tables](../../../engineering/quartet/results/). The 1,836,046 recorded state hashes include one reset per completed episode.

### Independent execution and sensing

The [replay checks](REPLAY.md) used the original GPU and software. Their collection ran from 08:49:57 to 10:27:35 UTC (1 h 37 min 38 s). The later export and motion analysis have separate timers. Idle time between these activities is excluded. No replay sent a model request, supplied a missing outcome or changed a study score.

| Stage | Distinct reruns | Commands | Summed episode seconds | Exact comparisons / original executions | Success changes |
|---|---:|---:|---:|---:|---:|
| Search | 5,440 | 527,088 | 11,089.74 | 6,376 / 6,376 | 0 |
| Validation | 2,260 | 224,288 | 4,586.12 | 3,840 / 3,840 | 0 |
| Assessment | 7,396 | 734,563 | 14,906.33 | 8,256 / 8,256 | 0 |
| **Total** | **15,096** | **1,485,939** | **30,582.19** | **18,472 / 18,472** | **0** |

Each distinct combination of stage, source and layout was executed once in isolation. Every [original execution](../../../engineering/quartet/replay/results/comparisons.csv) was compared with its counterpart, including repeated uses of a controller. The [fingerprint](../../../studies/report/replay.py) covers commands, states, normalized reset inputs and diagnostics. It excludes timing and the raw capture record. No comparison was missing, timing-censored or unexplained. This tests repeatability on this machine. A different renderer or time budget could change behavior.

A separate replay of 615,638 recorded commands took 12,639.61 summed worker seconds. It recovered every [public tip reading or missing reason](../../../engineering/quartet/replay/results/readings.csv) on all 6,376 search trials. The observer could measure the transverse offset on 2,621 trials. Other trials lacked a grip (1,466), placement command (824), visible opening (624), verified transport (464) or unobstructed view (377). The timing sums include parallel work, so they exceed elapsed time.

| Search recordings | Trials | Measured | Comparable | Rigid, mm | Wrist, mm | Constant, mm | Wrist closer than rigid | Wrist closer than constant |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| All | 6,376 | 2,621 | 2,587 | 5.45 | 1.27 | 2.98 | 2,156 | 2,079 |
| Distinct source and layout | 5,440 | 2,333 | 2,302 | 5.29 | 1.27 | 2.97 | 1,911 | 1,849 |
| Parents shown in placement edits | 432 | 291 | 289 | 6.39 | 1.27 | 3.84 | 245 | 251 |

The [three error columns](../../../engineering/quartet/replay/results/summary.json) give medians on the same comparable trials in each row. We measured the transverse distance to the true peg tip in the socket frame, offline only. The rigid prediction propagates the pickup estimate with the robot. The wrist estimate uses the last observation before the first placement command. The constant correction adds the median discrepancy on other measurable starts of the same slot to the rigid prediction. Without a second reading the trial is excluded from all three medians. These rows overlap. Camera accuracy at this instant alone cannot tell us whether the agent can use the information in a later edit.

### Placement analysis

The [post-result motion check](FOLLOWUP.md) replayed 1,448 distinct recordings and 144,411 commands from 16:55:41 to 17:03:02 UTC (441 elapsed seconds, 3,434.65 summed worker seconds). This covered every executed placement revision and all 54 distinct editable parents, some of which were themselves revisions. The [1,256 assigned pairs](../../../engineering/quartet/motion/pairs.csv) reuse parent recordings. The [summary](../../../engineering/quartet/motion/summary.json) and [full readings](../../../engineering/quartet/motion/readings.jsonl.xz) preserve that distinction.

| Public estimate or missing reason | Parent trials | First warning confirmed by true motion |
|---|---:|---:|
| Peg tip visible throughout the six frames | 112 | 111 |
| Tool motion, wrist estimate at start | 14 | 13 |
| Tool motion, pickup estimate at start | 17 | 14 |
| No placement command | 5 | — |
| Fewer than five consecutive placement commands | 32 | — |
| No usable tip estimate | 44 | — |
| No qualifying attempt near the opening | 134 | — |
| No warning after testing advance | 74 | — |

Of 54 parents, 42 had a physical event somewhere on the panel, 34 had a public warning and 32 had a warning confirmed on the same interval. We used the first warning on each start. The [request table](../../../engineering/quartet/motion/requests.csv) preserves all six invalid proposals and their 48 absent executions, 15 of which had a confirmed parent warning. Of 105 possible notes, 101 correspond to revisions that ran. Among those, 95 had a confirmed warning on one or more starts. The longest body with a note required 32,109 of 65,536 bytes. The message itself added at most 816 serialized bytes. No request was sent. See the [paired outcomes](RESULTS.md#could-a-warning-identify-where-to-edit).

### Illustrations

We replayed the [four examples](../../../engineering/quartet/videos/index.json) between 17:03:14 and 17:04:25 UTC. Every recording recovered its original sequence of states. Each film starts at reset and includes one frame per command, giving 339 frames from 335 commands. Both programs had deployment probability one in their group. Neither example required the fallback selection rule.

| Program | Start | Outcome | Commands | Frames |
|---|---:|---|---:|---:|
| [Fresh, set 12 slot 10](videos/fresh.py.txt) | 1390948726 | [Success](videos/fresh-success.mp4) | 44 | 45 |
| Same | 1858429120 | [Limit reached](videos/fresh-failure.mp4) | 100 | 101 |
| [Edit, set 25 slot 9](videos/wrist.py.txt) | 1736021936 | [Success](videos/wrist-success.mp4) | 91 | 92 |
| Same | 1858429120 | [Limit reached](videos/wrist-failure.mp4) | 100 | 101 |

Watch the [pairs](index.html#replays) or [repeat the physical checks](REPRODUCTION.md#repeat-the-physical-evaluations) with the full archive.
