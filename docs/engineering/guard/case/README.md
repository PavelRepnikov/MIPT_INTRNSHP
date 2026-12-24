# A guard protected two insertions in one previously generated program

**The fixed edit passed the [registered recovery criterion](../PLAN.md#experiment-1--one-fixed-repair).** On 8,192 new PegInsertionSide-v1 layouts, the guarded program retained all 64 original insertions with identical actions and states. It cleared 1,167 exceptions, two of which became insertions. The remaining 1,165 became misses. The absolute gain over the original was **0.0244 percentage points**.

This case was selected because a previous [2,048-layout experiment](../../recovery/confirmation/README.md) found two recoveries and one regression. This time all three sources, the complete sequence of new layouts and execution order were [committed in advance](../../../../engineering/guard/case/registration.json). There were no new model calls. The [other experiment](../PLAN.md#experiment-2--new-proposals-on-other-programs) excludes both successful sources from this family.

## Why equal totals can be misleading

| Deployment | Native insertions | Faults | Original wins kept | Kept with identical motion | Faults converted |
|---|---:|---:|---:|---:|---:|
| Original | 64 (0.781%) | 1,167 | 64 | 64 | 0 |
| Open | 64 (0.781%) | 0 | 62 | 48 | 2 |
| Guarded | 66 (0.806%) | 0 | 64 | 64 | 2 |

Running the edit everywhere traded two original wins for two new ones. The guard prevented both losses and suppressed no gain. It matched the designated source on **every** start, including the terminal outcome and every command and simulator state hash. Of the 7,025 starts with a default target, Open changed 1,292 motions. All 16 original insertions with both fits available changed motion under Open, including the two it lost.

| Initial estimates | Layouts | Original | Open | Guarded | Guarded source |
|---|---:|---:|---:|---:|---|
| Default only | 5,983 | 48 | 48 | 48 | Original |
| Both | 1,042 | 16 | 14 | 16 | Original |
| Square only | 645 | 0 | 2 | 2 | Edited |
| Neither | 522 | 0 | 0 | 0 | Edited |

The last three number columns count native insertions. The [assembler](../../../../engineering/guard/branch.py) checks for a default opening estimate once, from the first public RGB-D observation. It never uses the square fit, the quality of an estimate or a later exception to select the source. It leaves the three motion functions unchanged.

In the [original](../../recovery/confirmation/programs/parent.py.txt), line 151 reads `mem['target0']` during transport. Every one of the 1,167 missing-target starts produced a `KeyError` there. The [edited perception function](../../recovery/confirmation/programs/subset.py.txt) tries a square opening fit given an estimated face and fills in a geometric guess if it still lacks a target. It also changes some initialization logic. Both edited versions reproduced the full original prefix at each exception and then acted for longer. The two recovered insertions both had the square fit available at reset. This observation alone cannot identify which line was responsible.

## Four layouts changed success

| Layout | Scene seed | Initial estimates | Original | Open | Guarded |
|---:|---:|---|---|---|---|
| 383 | 1521750073 | Both | Inserted at 54 | Miss | Inserted at 54 |
| 3,904 | 1842110468 | Both | Inserted at 52 | Miss | Inserted at 52 |
| 4,972 | 1376731051 | Square only | Fault after 28 | Inserted at 57 | Inserted at 57 |
| 6,772 | 1516435123 | Square only | Fault after 35 | Inserted at 55 | Inserted at 55 |

Steps count executed commands. A miss here used all 100. In both regressions Open reached the aperture but failed the native insertion test.

## Watch the same start under three policies

These are the first examples in the [registered order](../PLAN.md#controls-and-verification). The left, middle and right views show the [original](videos/0170-parent.py.txt), [Open](videos/0170-open.py.txt) and [guarded](videos/0170-guard.py.txt) source respectively. Each frame after reset advances one command until the program stops. A hold label marks a frozen view. In the [interactive comparison](../index.html?study=case&slot=170&layout=383&clip=2#examples), choose a minimum gap to pause all three views at that command.

* [Conversion on layout 4,972](videos/0170-4972.mp4) shows both edits reach insertion at command 57 after matching the 28 commands preceding the original fault.
* [Protected insertion on layout 383](videos/0170-0383.mp4) shows the original and the guarded program insert at command 54. Open uses all 100 commands without inserting.
* [Cleared error on layout 1](videos/0170-0001.mp4) shows the most common result. The original stops at 79 commands. Both edited versions reach 100 without inserting.

There was no example of an Open gain suppressed by the guard. The [playback index](../../../../engineering/guard/case/videos/index.json) records this absence and includes the separate recordings, assigned sources and checksums for all three examples.

## Why reaching the aperture was insufficient

We [replayed the recorded commands](../../../../engineering/guard/case/approach/summary.json) for all 1,167 original faults and 64 wins. The [distance measurement](../../recovery/GEOMETRY.md#measurement) uses the peg head's depth and lateral and vertical violations at the same instant. It uses private coordinates only after scoring.

On every original exception the edit reproduced the complete original approach. Stopping both at the shorter duration left their minimum distances identical. Over the full repaired trajectories, 1,147 got closer and 20 tied. Median nearest distance was 372.95 mm for the original and 113.58 mm for the repair. Of the 57 repaired trajectories that reached the aperture, just two reached native depth. All 57 had a square fit. None of the 522 starts with neither estimate reached the aperture.

| Layout | Result being explained | Closest gap | Command | Remaining violation |
|---:|---|---:|---:|---|
| 383 | Open lost an original win | 8.86 mm | 90 | Depth only |
| 3,904 | Open lost an original win | 9.66 mm | 54 | Depth only |
| 4,972 | Original raised an exception | 368.15 mm | 23 | All three axes |
| 6,772 | Original raised an exception | 524.37 mm | 30 | All three axes |

The guarded program reached zero on these four layouts. The [per-execution measurements](../../../../engineering/guard/case/approach/episodes.csv.xz) include the first nearest step and axis violations. The replay deduplicated equal motions at each address and checked 156,903 commands in 2,414 recordings.

## Uncertainty for these fixed programs

| Quantity | Open, 95% Wilson interval | Guarded, 95% Wilson interval |
|---|---:|---:|
| Original insertion retained, 64 opportunities | 96.88% [89.30, 99.14] | 100% [94.34, 100] |
| Controller fault, 8,192 opportunities | 0% [0, 0.047] | 0% [0, 0.047] |
| Original fault converted, 1,167 opportunities | 0.171% [0.047, 0.623] | 0.171% [0.047, 0.623] |

The intervals condition on this program and its observed opportunities. Zero observed faults cannot establish zero future risk. There is no significance test for this case. All original wins were on the protected branch. The two additional insertions measure what the existing change could achieve on the branch that remained open to repair.

## Audit trail

The [assessment](../../../../engineering/guard/case/assessment.json) contains 24,576 complete executions, 2,367,804 commands and 2,392,380 state hashes. The three blocks ran in the registered order Guarded, Open, Original. Collection took 7,875.28 active seconds. Eight newly rendered observations differed from the saved reference by one RGB level in one channel. The simulator supplied the exact saved public observation in all runs.

The guard adds one call to the default estimator. Compared with the motion-matched source for each start, observed policy time changed by a median of +0.024 ms and a mean of −0.125 ms per episode. These tiny differences include load variation between blocks. They do not measure the isolated time cost of the extra call.

Read the [paired counts](../../../../engineering/guard/case/results/summary.json), [program bytes](../../../../engineering/guard/case/results/sources.json.xz), [reset flags](../../../../engineering/guard/case/results/frames.csv.xz) and [trial records](../../../../engineering/guard/case/results/test.csv.xz). The raw sequence of commands is retained separately from the compact tables. Use the [verification guide](../REPRODUCTION.md) to reproduce the measurements.

A [clean offline repetition](../../../../engineering/guard/case/replication/summary.json) reran all 24,576 sources and starts with four workers in 9,615.60 active seconds. Every comparison matched, including the delivered reset, 2,367,804 commands, state hashes, milestones and native results. The [comparison table](../../../../engineering/guard/case/replication/comparisons.csv) records a row per original execution. This verifies the recorded behavior on these layouts. It adds no new layouts to the estimate.
