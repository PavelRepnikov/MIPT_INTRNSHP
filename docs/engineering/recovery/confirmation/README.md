# Could the repair keep a successful motion?

[Decision rule](PLAN.md) · [Registered programs](../../../../engineering/recovery/confirmation/registration.json) · [Paired records](../../../../engineering/recovery/confirmation/results/episodes.csv.xz) · [Watch on the same starts](../index.html#case) · [Reproduce](REPRODUCTION.md)

**The edit fixed all 296 observed exceptions and recovered two insertions, but lost one of the original 15 wins. It failed the registered preservation criterion.** The [first recovered win](videos/replication-0754.mp4) and [the loss](videos/replication-1002.mp4) show why counting only the total, 16 versus 15, would miss an important difference.

## How this case was chosen

On 64 fresh starts in the [phase experiment](../subsets/README.md), two of 48 original programs both inserted and raised exceptions. Draft 201 kept its original code under all decisions. Draft 170 was the one example where a selected program kept a win and cleared every fault. We chose it after seeing that panel. We froze its [four sources](../../../../engineering/recovery/confirmation/programs/) and the decision rule before using any of the new starts.

The first 64 starts explain the choice. Only the 2,048 new starts evaluate it. The two panels have no shared seeds or physical layouts. One new layout contributes the same initial physical state and public camera frame to all four programs. We never use their outcomes to change code or select a different program.

### Where the error arose

The [original program](programs/parent.py.txt) stores a target in a dictionary if it has one. It tries a square opening estimate only if a target is already present. Later, `transport` reads `target = mem['target0']` unconditionally on line 151. The missing key interrupts the motion.

* **Perception only** replaces `perceive` from the original with the definition in the [full DeepSeek reply](programs/full.py.txt). The [resulting program](programs/subset.py.txt) tries the square estimate when the key is missing. If necessary it stores a pose derived from the face or the peg. It also changes grasp initialization. The other three function definitions remain fixed.
* **Full** uses all four functions from the same reply.
* **Other** takes [perception, grasp and placement](programs/other.py.txt) together. The original transport function still reads the key. The Site rule had kept the parent, so there is no fifth program.

The ranking that chose the perception-only candidate had access to the eight original challenges. It used no information from the 64 later starts. Choosing that particular example for further study did use those results.

## What we observed on the first 64 starts

The [earlier records](../../../../engineering/recovery/confirmation/example/episodes.csv) include ten original errors and one insertion. At [start 6](videos/discovery-0006.mp4) the original faulted. At [start 9](videos/discovery-0009.mp4) it inserted. Perception only matched all 59 original commands and 60 state hashes on that win. It continued every nonempty prefix of the ten faulting motions, each time without inserting. Full also kept the insertion in 55 commands. Other lost it. The [summary](../../../../engineering/recovery/confirmation/example/summary.json) gives the full counts.

| Program | Wins | Faults | Original wins kept | Exact wins | Faults to wins | Faults to misses |
|---|---:|---:|---:|---:|---:|---:|
| Original | 1 | 10 | — | — | — | — |
| Perception only | 1 | 0 | 1 | 1 | 0 | 10 |
| Full | 1 | 0 | 1 | 0 | 0 | 10 |
| Other | 0 | 0 | 0 | 0 | 0 | 10 |

## What happened on the new 2,048 starts?

**Decision rule.** We required complete paired observations, at least one original win and at least one original missing-key exception on line 151. Given those opportunities, the primary candidate had to retain every original insertion on its own start and have no controller faults. Gains elsewhere could not replace a loss. The two other changes were descriptive comparisons.

All 8,192 trials were observed. On 296 starts the original raised the same `KeyError` on line 151. Each replacement cleared all 296 faults, with zero new ones. Only the perception change converted any of those starts into an insertion. It also continued all 296 motions with exactly the original commands and state hashes up to the exception. Neither larger change continued any of them.

| Program | Wins | Kept | Kept exactly | Lost | Gained | Faults | Faults to wins | Faults to misses |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Original | 15 | — | — | — | — | 296 | — | — |
| Perception only | 16 | 14 | 10 | 1 | 2 | 0 | 2 | 294 |
| Full | 8 | 4 | 0 | 11 | 4 | 0 | 0 | 296 |
| Other | 6 | 2 | 0 | 13 | 4 | 0 | 0 | 296 |

Each larger change gained four wins on original misses that had reached the horizon. Both changed all 2,048 trajectories. Perception only matched 1,403 original motions exactly. At [the first original win](videos/replication-0151.mp4), it too inserted after 51 commands, using a different motion. At [the first original exception](videos/replication-0001.mp4), it ran to the limit without inserting. All misses for all programs reached 100 commands.

### Uncertainty across fresh layouts

Values are percentages with descriptive 95% Wilson intervals. Retention uses the 15 starts on which the original won. Conversion uses the 296 on which it faulted. The [full estimates](../../../../engineering/recovery/confirmation/results/summary.json) have no multiplicity correction. They condition on these four fixed programs and approximate independent draws of layouts.

| Program | Fault rate over 2,048 | Retained among 15 | Converted among 296 |
|---|---:|---:|---:|
| Original | 14.45 [13.00, 16.04] | — | — |
| Perception only | 0 [0, 0.19] | 93.33 [70.18, 98.81] | 0.68 [0.19, 2.43] |
| Full | 0 [0, 0.19] | 26.67 [10.90, 51.95] | 0 [0, 1.28] |
| Other | 0 [0, 0.19] | 13.33 [3.74, 37.88] | 0 [0, 1.28] |

### All three starts where the perception change gained or lost an insertion

* At [start 754](videos/replication-0754.mp4), seed `951545780`, the robot grasped on command 18 and lifted on 26. The original stopped with the missing key after 31 commands. The change matched those 31 commands and 32 states, reached the aperture on command 48 and inserted on 51.
* At [start 1002](videos/replication-1002.mp4), seed `939877817`, the programs shared 31 commands and 32 states before diverging. Both reached the aperture at 44. The original inserted at 47. The changed program ran out of time at 100.
* At [start 1737](../index.html?case=1737#case-events), seed `1949446659`, the grasp was at 22 and lift at 30. The original faulted after 35 commands. All 35 commands and 36 states matched. The changed program reached the aperture at 54 and inserted at 57.

The [12 raw execution records](../../../../engineering/recovery/confirmation/trajectories.json.xz) include all four programs on these starts. The [portable checker](../../../../engineering/recovery/confirmation/trajectories.py) identifies the changed starts from the full table and recomputes the shared prefixes. This extract was added after analysis. The [video rule](../../../../engineering/recovery/confirmation/example.py) picks the first instance of each event, so the second conversion is available in the records only.

## When did the target estimates differ?

The [camera diagnostic](SENSORS.md) is descriptive. We specified it after comparing the generated functions and the initial discovery outcomes, before measuring the two fits or running the fresh layouts. The comparison uses the original public camera buffers and the same helpers as the diagnostic survey. It follows only the original and the perception change.

On the [first 64 starts](../../../../engineering/recovery/confirmation/sensors/discovery.csv), all ten missing-key exceptions occurred without a default estimate. In five cases a square estimate was available and in five neither fit was available. All 43 exact motion matches came on the 45 starts with only a default estimate, including the sole original win. All nine motions with both estimates changed. The two estimates differed by a median of 0.532 mm and a maximum of 0.841 mm on those nine starts.

On the [fresh layouts](../../../../engineering/recovery/confirmation/sensors/replication.csv), the peg and face estimates were present every time. The two opening estimates were less consistent.

| Opening estimates | Starts | Original faults | Original wins | Perception wins | Exact motions |
|---|---:|---:|---:|---:|---:|
| Default only | 1,480 | 0 | 10 | 10 | 1,403 |
| Both | 272 | 0 | 5 | 4 | 0 |
| Square only | 181 | 181 | 0 | 2 | 0 |
| Neither | 115 | 115 | 0 | 0 | 0 |

Both conversions came on starts with only a square estimate. All 115 cases with neither estimate became misses. All ten wins with only the default estimate retained the exact original motion. With both estimates available, every motion changed. The estimate translations differed by a median of 0.461 mm and a maximum of 1.873 mm on those 272 starts. The separation on the lost win was 0.765 mm.

Availability is a property of the first observation. Agreement between fits does not establish accuracy. A controller can revisit perception or alter motion for reasons unrelated to either fit. Treat the comparison as a description of behavior, with no causal attribution to individual lines.

## How close were the other attempts?

**Among the 294 remaining misses after the perception change, the best approach was still 69.98 mm outside the insertion region.** The median closest distance was 110.60 mm. All 15 aperture events, including the two wins, occurred on starts with only a square estimate. When neither estimate was available, the three revisions all ran without a fault but never reached the aperture.

This is a [post-result measurement](APPROACH.md) based on the original outcomes. We replayed the saved commands from all four programs on every original fault or win. We verified all 102,076 commands and the corresponding state hashes in 1,244 trajectories. No program saw a distance, and no policy was executed again for this diagnostic. The [complete table](../../../../engineering/recovery/confirmation/approach/episodes.csv) and [coordinates](../../../../engineering/recovery/confirmation/approach/coordinates.json.xz) include the first closest step on every trajectory and the positions needed to reconstruct it.

| Original starts | Program | Starts | Aligned | Aperture | Depth | Wins | Gap on failures, mm · min / median / max |
|---|---|---:|---:|---:|---:|---:|---:|
| All faults | Original | 296 | 31 | 0 | 0 | 0 | 125.39 / 367.45 / 579.85 |
| All faults | Perception only | 296 | 122 | 15 | 2 | 2 | 69.98 / 110.60 / 546.93 |
| All faults | Full | 296 | 118 | 10 | 0 | 0 | 67.81 / 112.92 / 546.93 |
| All faults | Other | 296 | 122 | 8 | 0 | 0 | 69.67 / 111.55 / 546.93 |
| Square only | Original | 181 | 24 | 0 | 0 | 0 | 125.39 / 362.32 / 570.09 |
| Square only | Perception only | 181 | 108 | 15 | 2 | 2 | 69.98 / 102.01 / 546.93 |
| Square only | Full | 181 | 104 | 10 | 0 | 0 | 67.81 / 103.48 / 546.93 |
| Square only | Other | 181 | 108 | 8 | 0 | 0 | 69.67 / 103.69 / 546.93 |
| Neither estimate | Original | 115 | 7 | 0 | 0 | 0 | 176.90 / 374.67 / 579.85 |
| Neither estimate | Perception only | 115 | 14 | 0 | 0 | 0 | 80.51 / 139.91 / 321.58 |
| Neither estimate | Full | 115 | 14 | 0 | 0 | 0 | 86.49 / 142.32 / 386.43 |
| Neither estimate | Other | 115 | 14 | 0 | 0 | 0 | 82.03 / 141.14 / 387.33 |
| All wins | Original | 15 | 15 | 15 | 15 | 15 | — |
| All wins | Perception only | 15 | 15 | 15 | 14 | 14 | 72.70 / 72.70 / 72.70 |
| All wins | Full | 15 | 15 | 14 | 4 | 4 | 52.12 / 74.46 / 83.74 |
| All wins | Other | 15 | 15 | 13 | 2 | 2 | 1.37 / 74.63 / 80.06 |

The two estimate groups partition the 296 original faults. For each program, **aligned** counts starts where the peg head was within both transverse tolerances at some step. **Aperture** adds a shallow depth requirement. **Depth** counts starts that ever met the full depth criterion, regardless of alignment. In these recordings every depth match was also a native success. A gap is the minimum Euclidean distance to the simulator's success region after any accepted command. Failures here include exceptions. An interrupted controller had less time to approach the goal. The [summary](../../../../engineering/recovery/confirmation/approach/summary.json) retains the separate counts.

* On the [first conversion](../index.html?case=754#case-events), all three changed programs reached the aperture on command 48. Perception only inserted on 51. Full and Other still lacked 72.72 and 72.88 mm of depth at their closest commands.
* On the [second conversion](../index.html?case=1737#case-events), all three reached the aperture on command 54. Perception only inserted on 57. Full and Other were 69.34 and 69.67 mm short at their closest commands.
* On the [lost win](../index.html?case=1002#case-events), the perception change came closest at command 70. At that step it was within both transverse tolerances and **72.70 mm short in depth**. The two camera translations had differed by only 0.765 mm at reset. Input disagreement and final trajectory differences are distinct quantities. This comparison cannot identify the cause of the loss.

## Repeatability and scope

A [separate four-worker repeat](../../../../engineering/recovery/confirmation/replication/summary.json) reproduced all 8,192 fixed-program executions, including all 796,497 commands. Each motion matched its own original record under the [comparison rule](../REPLAY.md). Both gains and the loss repeated. On seed `112658056` the camera recapture in each of the four runs differed from the saved frame by one level in one RGB channel. The programs all received the saved public frame. No delivered input, action, physical state hash, milestone or outcome changed.

The original collection used 40.97 active minutes with eight workers. The repeat used 48.97 active minutes with four. It used the same machine and simulator. The [comparison table](../../../../engineering/recovery/confirmation/replication/comparisons.csv) lists every repetition. These repeated measurements provide no additional independent layouts.

The result concerns this single model-written repair, one task and a distribution of starting layouts. The additional runs involved no new model calls. They cannot estimate how often a new DeepSeek request would discover a similar edit. Use the [randomized experiment](../RESULTS.md) for a comparison of feedback across parents.
