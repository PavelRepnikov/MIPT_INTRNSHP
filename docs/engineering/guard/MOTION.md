# Did the repair change the approach or simply run longer?

**Both happened.** On the 701 assessment starts that originally raised an exception, Focused brought the peg head closer on 643 if we allowed the entire repaired trajectory. Restricting both trajectories to the same number of commands reduced this to **137**. None of the 701 Focused trajectories reached native insertion depth.

This [diagnostic](DIAGNOSTICS.md) was specified before opening the assessments. The sensor availability splits and individual examples below describe the recorded behavior. The observations did not change the [registered score](RESULTS.md). The [fixed repair](case/README.md#why-reaching-the-aperture-was-insufficient) has its own sample.

## Identical starting point, two time windows

We replayed the recorded commands for every original exception (701), original insertion (843) and original completed miss where a method inserted (one). That last example was selected by its outcome and cannot estimate a rate per miss. The physical replay checked each state hash, reset, milestone and native result. Matching motions at the same address shared one replay. We used 2,636 recordings with 204,554 commands to reconstruct 7,725 method rows.

We measure the [distance](../recovery/GEOMETRY.md#measurement) of the peg head to the simulator's success region in millimetres. At each command it must simultaneously meet a depth threshold and two transverse tolerances. The nearest point is the first minimum over the recorded commands. A zero distance corresponds to native insertion. This diagnostic uses private coordinates **only after scoring**. It cannot certify collision-free motion or the fit of the peg along its full length.

* **Common duration** uses the first `min(original length, revised length)` commands from each recording.
* **Full duration** gives each recording its actual endpoint. A revision can improve its closest distance by running past the original exception.

| On the 701 original errors | Compared | Closer at common duration | Closer at full duration | Median of closest distances, full | Reached aperture | Reached depth |
|---|---:|---:|---:|---:|---:|---:|
| Original | 701 | — | — | 384.52 mm | 0 | 2 |
| Open | 701 | 113 | 506 | 161.85 mm | 10 | 1 |
| Post or Wrapped | 701 | 113 | 506 | 161.85 mm | 10 | 1 |
| Focused | 701 | 137 | 643 | 149.27 mm | 11 | 0 |
| Focused, exact continuations | 363 | 0 | 317 | 157.24 mm | 10 | 0 |
| Focused, other trajectories | 338 | 137 | 326 | 142.30 mm | 1 | 0 |

The final two rows partition Focused. In each comparison all other pairs tied on distance. No pair got farther at either window. On these starts Open still had 122 errors. The distance comparisons include them. Depth alone can occur far from the opening on the other axes, as in the two original trajectories. The aperture criterion checks transverse alignment at a shallower depth than insertion. No trajectory met both native conditions even on separate steps.

Focused met both transverse tolerances at some time on 110 of the 701 starts. Only 11 also met the aperture criterion and only one came within 5 mm of insertion. A shift in the median over full trajectories says little about how close most programs were to succeeding.

## Where did progress occur?

| Initial availability | Original faults | Focused lifts | Closer at common duration | Closer at full duration | Median nearest, full | Reached aperture |
|---|---:|---:|---:|---:|---:|---:|
| Square only | 101 | 76 | 0 | 77 | 114.61 mm | 10 |
| Neither estimate | 600 | 549 | 137 | 566 | 151.10 mm | 1 |

All 101 faults with a square fit came from programs 21 and 31. The repaired programs matched the original movements through the exception in every case. The nearest miss across the 701 was program 31 on layout 608. At command 78 it was 4.27 mm short in depth while meeting both transverse constraints. This is a post hoc minimum. All 137 improvements at a common duration occurred when neither estimate was present. A lift or an early approach can happen before the failure being repaired.

The original and all revisions inserted on the same 41 missing-default starts, each of which had the square fit available. Thus the absence of a default target describes two quite different situations. The square-only group includes some viable existing controllers. No program solved any of the 47 layouts with neither estimate.

## The only change in task success

[Program 21 on layout 456](videos/0021-0456.mp4) is outside the 701. It had **both** estimates and the original made a complete attempt. The [public frame](../../../engineering/guard/exposure.json) gave two estimated opening heights 0.203 mm apart. Their first differing command and first differing state were both number 29. The original, Post, Wrapped and Focused recorded identical trajectories and ended 0.534 mm short in depth. Open met all three conditions at the last command. With a single difference, the observations cannot determine which estimation strategy would be more accurate on future layouts.

Inspect the [row-level distances](../../../engineering/guard/approach/episodes.csv.xz), [recorded coordinates](../../../engineering/guard/approach/coordinates.json.xz), [summary](../../../engineering/guard/approach/summary.json) and [time and input hashes](../../../engineering/guard/approach/manifest.json). Run `python3 -S -m guard.trajectory main` to reproduce these measurements from the released coordinates without loading a simulator or executing any model code.
