# Can a change protect an existing insertion?

[Selection plan](PLAN.md) · [Frozen choices](../../../../engineering/recovery/transfer/choices.json) · [Matched outcomes](../../../../engineering/recovery/transfer/results/paired.csv) · [Explore transfers](../index.html#preserve) · [Reproduce](REPRODUCTION.md)

**One autonomous transfer eliminated 75 errors while retaining all nine observed insertions on the same starts.** A program from an earlier study accepted a perception function from the context revision of draft 54. On 512 new starts, it had zero controller faults. Each of the 75 cleared errors became a 100-command miss. It added no insertions. For the other recipient, no function passed validation.

[Watch a retained win](videos/kept.mp4) · [Watch a cleared exception](videos/fallback.mp4) · [Original source](videos/0001-parent.py.txt) · [Transferred source](videos/0001-context.py.txt)

The [main repair comparison](../RESULTS.md) required a change to reduce faults and retain each original challenge win. All 48 eligible parents had zero challenge wins. The second requirement could never reject a proposal there. We therefore looked for cases where a working behavior and an exception had both been observed **before** selection.

## Two earlier programs

We examined the complete 20-start validation panels in three earlier collections. We counted exact program bytes once per study and kept every program with an insertion and a policy exception. Both qualifying programs also showed these two behaviors in the published assessments. We knew the historical outcomes before this experiment. Those assessments supply no independent test here.

| Earlier experiment | Unique programs | Qualifying | Used as recipient | Validation wins | Validation errors |
|---|---:|---:|---|---:|---:|
| [Main](../../../studies/report/results/registered/panels.csv) | 92 | 1 | Repetition 30 | 1 | 2 |
| [Wrist](../../wrist/detail/results/validation.csv) | 101 | 0 | — | — | — |
| [Allocation](../../../../engineering/quartet/results/episodes.csv) | 113 | 1 | Set 25 | 1 | 1 |

We used all 48 original parents and their three proposed revisions as a fixed library. For each recipient, the automated search tried to replace one complete function at a time. Each donor condition had 192 opportunities, one per parent and function. It charged unavailable changes to their slots. It executed exact copies once per recipient and layout. The [source inventory](../../../../engineering/recovery/transfer/results/sources.json) and [full proposal list](../../../../engineering/recovery/transfer/results/opportunities.csv) record every choice. No human reconciled the programs' shared memory, edited a motion or picked a donor. The study involved no new inference.

## What passed validation?

The [registration](../../../../engineering/recovery/transfer/registration.json) set the order and budget. A change had to keep the original insertion on its own layout and reduce the total number of faults across the 20 validation starts. Among passing changes the search preferred more insertions, then fewer faults, then earlier priority in a shared random permutation. It chose separately for each donor condition. A fallback retains the recipient. The original source itself had to reproduce all 20 recorded outcomes before the changed programs ran.

**Both original validation vectors matched.** Main inserted on start 12 and reported a `TypeError` on starts 8 and 9 while indexing its target in `transport`. Allocation inserted on start 17 and had a `KeyError` on start 4 when the same function requested `mem['target']`.

The two recipients have the same valid and distinct counts per condition. In the table, Reduced counts changes with fewer faults. Lost and Passed partition those changes by whether the old win was lost or retained. The final column shows the pair number and original draft of the selected donor. All selected changes replaced the perception function.

| Recipient | Donor | Valid / 192 | Distinct | Reduced | Lost | Passed | Pair · Draft |
|---|---|---:|---:|---:|---:|---:|---|
| Main | Original drafts | 192 | 192 | 48 | 47 | 1 | [44 · 417](../index.html?pair=44#inspect) |
| Main | Masked | 184 | 184 | 49 | 47 | 2 | [44 · 417](../index.html?pair=44&arm=masked#inspect) |
| Main | Ordinary | 168 | 168 | 45 | 44 | 1 | [44 · 417](../index.html?pair=44&arm=usual#inspect) |
| Main | Context | 184 | 184 | 53 | 51 | 2 | [42 · 54](../index.html?pair=42&arm=context#inspect) |
| Allocation | Original drafts | 192 | 192 | 0 | 0 | 0 | — |
| Allocation | Masked | 184 | 184 | 0 | 0 | 0 | — |
| Allocation | Ordinary | 168 | 168 | 0 | 0 | 0 | — |
| Allocation | Context | 184 | 184 | 0 | 0 | 0 | — |

Across donor conditions there were **683 distinct changes per recipient**. The 728 valid opportunities per recipient included 45 repeats across conditions. The 40 unavailable opportunities came from ten unchanged model replies. The shared permutation selected priority 91 for the first three conditions and priority 55 for Context. Each selected program had one insertion and zero validation faults.

For Main, 186 distinct changes eliminated both faults. **180 of those 186 also eliminated the only insertion.** Of those 180, 95 replaced perception, 84 grasp and one transport. Every one then missed all 20 starts. The preservation requirement rejected them even though each would have passed a check for error reduction alone. No instance of an original error became an insertion.

Only six changes both retained the insertion and removed all faults. Each inserted on the original start after 64 commands, compared with 67 originally. None of their 20 complete motions exactly matched the original. These six different sources produced just two different sets of motions on the 20 starts. The four versions originating from pair 44 shared one set. This comparison uses complete command and state sequences, as described in the [motion check](REPRODUCTION.md#check-whether-different-sources-made-the-same-motions).

For Allocation, no distinct change reduced the single error. Of 683 variants, 488 failed with controller faults on all 20 starts. All four donor conditions therefore deployed the original. The shared API lets the agent assemble a valid program even when the functions disagree about the contents of memory.

## New layouts

The [eight choices](../../../../engineering/recovery/transfer/results/choices.csv) were committed before any new reset. All programs faced the same 512 layouts. The unit is a matched assignment to a recipient, donor condition and start. Native insertions, lost wins, new faults and conversions use the original on that same start as the reference. Reusing the recipient cannot demonstrate repair.

All 5,120 assigned positions were observed. On Main, four different changes advanced. Three came from the same donor pair and were identical in every command and state hash to one another over all 512 starts. They are separate source strings. Each achieved the same partial repair. The fourth, from the context revision of draft 54, eliminated all 75 original errors. On Allocation, all four conditions refer to the unchanged recipient. The [paired results](../../../../engineering/recovery/transfer/results/paired.csv) show every assignment separately.

| Recipient | Deployment | Wins | Kept | Lost | Gained | Faults | Cleared | New faults | Faults to wins | Faults to misses |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Main | Original | 9 | — | — | — | 75 | — | — | — | — |
| Main | Draft | 9 | 9 | 0 | 0 | 29 | 46 | 0 | 0 | 46 |
| Main | Masked | 9 | 9 | 0 | 0 | 29 | 46 | 0 | 0 | 46 |
| Main | Ordinary | 9 | 9 | 0 | 0 | 29 | 46 | 0 | 0 | 46 |
| Main | **Context** | **9** | **9** | **0** | **0** | **0** | **75** | **0** | **0** | **75** |
| Allocation | Original and every fallback | 21 | 21 | 0 | 0 | 20 | 0 | 0 | 0 | 0 |

All nine kept wins used different motions from the original. The context transfer inserted three commands earlier in every case. The original perception phase sent four open-gripper commands before advancing. The transferred function advances after one. The [first example](videos/kept.mp4) is start 118, seed 2050628925. The original inserted after 57 commands and the new program after 54. The comparison establishes preservation of the outcome on those starts. It does not show that the underlying command or state sequence stayed intact.

### Why did some repairs leave 29 faults?

We checked the public camera fits **after reading the paired outcomes**. Of the 512 starts, 436 had a default target estimate. All nine wins fall in this group. None of the four replacements introduced a fault. The other 76 starts explain the difference between the two distinct sets of motions.

| Initial estimates | Starts | Original faults | Draft, masked or ordinary | Context |
|---|---:|---:|---:|---:|
| Default available | 436 | 0 | 0 | 0 |
| Square only | 46 | 46 | 0 | 0 |
| Neither | 30 | 29 | 29 | 0 |

The original perception function stored `None` for an unavailable target and attempted a square opening fit only when a target already existed. The donor from pair 44 attempts a square fit if the first estimate is missing. The donor from pair 42 attempts that fit whenever the face is available and supplies a fixed pose at `[0, 0.22, 0.02]` if both estimates are missing. That code came verbatim from DeepSeek. The comparison cannot isolate the effect of this line from the rest of the replacement function.

[Start 4](videos/fallback.mp4), seed 925010117, was the first cleared Main fault without either opening estimate. The original stopped after 35 commands. The changed program ran to 100 and missed. That behavior improves the fault count. It provides no evidence that the fallback pose is accurate. The [clip index](../../../../engineering/recovery/transfer/videos/index.json) contains the grouped camera results and hashes of each complete panel's motions.

## Scope and reproducibility

We charged 30,760 screen positions to cover the 1,536 opportunities and two unchanged recipients on 20 starts. The 27,360 executed episodes issued 1,449,639 commands, including 68 insertions, in 101.58 active minutes. All 4,104 batches completed.

The fresh comparison used 3,072 executions, 293,143 commands and 16.62 active minutes across 384 completed batches. The 66 physical insertions comprise five runs of each of the nine Main wins and one run of each of the 21 Allocation wins. There were no uncertain or interrupted observations. Both stages together took 118.20 active minutes and 30,432 executions.

A [separate four-worker repeat](../../../../engineering/recovery/transfer/replication/summary.json) reproduced all eight choices and matched [every execution](../../../../engineering/recovery/transfer/replication/comparisons.csv). It took 107.47 active minutes for validation and 19.45 minutes for assessment. Two fresh captures differed slightly from the original buffers, one by a single level in one RGB channel and one by a single level in two channels. All public inputs supplied to the programs were identical. The successful action sequences and physical state hashes matched each program's own original recording exactly.

This measures transfer of existing DeepSeek functions under a large simulator budget. The agent received no new request to edit these recipients directly. The programs share a public API, yet their internal dictionaries can use different keys, units and conventions. There are only two recipients. Additional starts describe these programs more precisely. They do not provide more independent recipient programs.

See the [within-program experiment](../subsets/README.md) for smaller changes from the recipient's own revision, and the [fixed case](../confirmation/README.md) for a separate replication of one such change.
