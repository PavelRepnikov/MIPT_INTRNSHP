# Can the agent tell when it is carrying the frame?

[Compare the signals and watch the motion](index.html) · [Frozen design](README.md) · [Look at the five examples](CASES.md) · [Earlier lift audit](../TOOL_RESULTS.md)

**The robot recognized 121 of 185 real frame lifts on 20 new layouts. It never declared a lift in the 1,595 negative trials.** Just six programs supplied 120 of those detections. Every detected lift came from the first of five matched repetitions. The extra evidence changed none of the 25 selected programs. No program assembled a frame.

## Distinguishing an attempt from a complete pose

ToolHang requires inserting a frame into a stand before hanging a wrench on it. The original progress monitor can give credit for lifting either object. The stricter observer looks for evidence of the full pose of the frame. In the [earlier replay](../TOOL_RESULTS.md) it missed every one of 57 distinct lifted-frame trajectories. Some sustained a lift for several seconds.

The new [Tentative signal](../../../../studies/report/frame_cues.py) uses the robot's own grip and its estimated motion. Require two consecutive checks on the same grip five commands apart, each predicting at least 25 mm of frame rise above pickup. Shaft additionally requires the original image test for the long bar at either check. Neither signal changes the robot's motion. Only the evaluator can use actual frame lift for scoring.

## Search recordings

We replayed all 1,736 recorded search episodes in 646 groups of identical streams, phase traces and diagnoses. Replay took 781.7 active seconds and used the saved commands. This is calibration evidence. We had seen the earlier failures when we designed the signals. All 57 positive streams and all 589 negatives enter the comparison. The first cue in an episode can precede the actual lift, so we also count first detections during a lift.

| Signal | Correct detections | False alarms | Misses | Correct negatives | First cue during lift | False alarms with wrench lift |
|---|---:|---:|---:|---:|---:|---:|
| Generic lift | 33 | 48 | 24 | 541 | 0 | 48 |
| Generic carry | 3 | 48 | 54 | 541 | 1 | 48 |
| Strict | 0 | 0 | 57 | 589 | 0 | 0 |
| Tentative | 32 | 0 | 25 | 589 | 32 | 0 |
| Shaft | 31 | 0 | 26 | 589 | 31 | 0 |

All 166 execution errors were negative with no cue. Limiting the table to the 480 valid streams therefore removes 166 correct negatives in every row. At the level of all 1,736 records, Tentative detected 100 of 177 frame lifts. The generic monitor's lift cue detected 101 but also credited 73 wrench lifts without a frame lift. See [all four ways of counting](search/accuracy.csv), the [episode records](../../../../studies/report/cues/search/episodes.csv) and [timestamp evidence](../../../../studies/report/cues/search/samples.json.xz).

### Why the new cue did not change selection

The 100 detected lifts came from the first matched repetition. All five of those searches already had leaders tied for the most detections or strictly ahead. For B, C, D and unrestricted A, the leader had eight detected lifts on the eight search starts. For fresh E the leader had one. In the remaining **20 searches no candidate earned this cue**. Substituting it as the first tie break after native success therefore preserved all 25 final leaders, representing 14 distinct programs.

We [committed the two sets of choices](../../../../studies/report/cues/search/choices.json) and the [videos](../../../../studies/report/cues/videos/index.json) at `73f8d72` before the new layouts. No performance on the new panel could change this selection. A better detector can give the model information during generation even when it cannot change the final ranking. That use requires a new search.

### Five examples chosen before measuring these signals

| Search example | First frame lift | First Tentative | First Shaft | Recorded video |
|---|---:|---:|---:|---|
| [Smallest tip error](index.html?stream=25) | 81 | 83 | 83 | [Watch](videos/small.mp4) |
| [Largest tip error](index.html?stream=1) | 71 | 73 | — | [Watch](videos/large.mp4) |
| [Closest approach](index.html?stream=14) | 73 | — | — | [Watch](videos/closest.mp4) |
| [Longest hold](index.html?stream=57) | 867 | — | — | [Watch](videos/longest.mp4) |
| [Briefest hold](index.html?stream=55) | 52 | — | — | [Watch](videos/brief.mp4) |

A correct motion cue need not identify the tip accurately. The largest-error example triggered Tentative while lifted, but its median tip error was 63.4 mm. The attempt that got closest to the stand triggered neither new cue. Missing evidence of a grip can prevent the later checks. A cue about pickup is insufficient to guide assembly.

## Fresh development layouts

We evaluated all 89 distinct programs from 150 eligible slots on 20 additional starts. All 1,780 trials ran to the 1,000-command horizon with no loss, execution error or success. These were 1,780 distinct recorded streams. Collection took 3,345.2 active seconds. Fixed-action replay and labeling took another 2,304.2 seconds. The experiment required no model requests.

| Signal | Correct detections | False alarms | Misses | Correct negatives | First cue during lift | False alarms with wrench lift |
|---|---:|---:|---:|---:|---:|---:|
| Generic lift | 125 | 162 | 60 | 1,433 | 3 | 161 |
| Generic carry | 2 | 161 | 183 | 1,434 | 0 | 161 |
| Strict | 0 | 0 | 185 | 1,595 | 0 | 0 |
| Tentative | 121 | 0 | 64 | 1,595 | 121 | 0 |
| Shaft | 120 | 0 | 65 | 1,595 | 120 | 0 |

Tentative recognized 65.4% of lifts. Its first signal followed the start of a real frame lift by one command in 41 cases and two in 80. The generic lift cue covered four more positive episodes, but its first signal coincided with a frame lift in only three. Many of its false alarms involved the wrench.

### How many different programs did it recognize?

Only 11 of the 89 programs lifted the frame on any new start. Seven produced a Tentative detection, all from the first matched repetition. Six lifted and triggered the cue on all 20 starts. A shared founder lifted on 18 and triggered it on only one. Two other programs lifted on all 20 starts with **no** detection. The last two lifted on six and one starts respectively, also without a detection. The large trial count therefore describes relatively few distinct pickup strategies. The observed precision cannot establish that the cue is reliable for independent searches.

Both sets of leaders lifted the frame in 101 of 500 scored positions, including repeated uses of the same selected source. Of these lifts, 98 came from repetition 1 and three from repetition 5. The paired differences for all four outcomes were zero in all five blocks. No leader assembled the frame. The [full pools](../../../../studies/report/cues/results/programs.csv) contained at least one program that could lift on a new start in 11 searches. The leaders did so in eight. Both rules missed a positive program in fresh repetition 4 and phase and clearance repetition 5. Neither missed a program capable of assembly on this panel.

**Implication for the next search.** The cue is a candidate for telling the agent which early motion to preserve. Keep the indication tentative, distinguish a missing grip estimate from evidence of a drop, and separately measure motion toward the stand. To test its value, expose it before generating revisions in a new search and count independent discoveries of sustained pickup and assembly. A new final tie break alone had no leverage in these archives.

[Offline checks and replay commands](../REPRODUCTION.md#does-the-progress-cue-identify-the-right-object) · [New panel records](results/episodes.csv) · [Signal counts](../../../../studies/report/cues/results/accuracy.csv) · [Frozen leaders on new layouts](../../../../studies/report/cues/results/summary.json) · [Journal index](../../../../studies/report/cues/evidence/development.json)
