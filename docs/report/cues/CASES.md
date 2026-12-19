# Which ToolHang search trajectories are shown?

We chose five illustrative contrasts after the [lift diagnostic](../TOOL_RESULTS.md) and before measuring the [new cues](README.md). These are extremes from the original **search**, selected for interpretation. They have no part in the sampling of test examples or the new development panel.

Use the 57 distinct streams in the published [stream table](../results/tool-lifts/streams.csv). Take the first stream attaining each extreme in table order. If a trajectory was shared across slots, use the first matching assignment to show its code. Show every frame starting at reset. Replay fixed commands and check all state digests, task events, layout, public reset and termination. Do not query another policy or the language model.

| Example | Selection | Stream number |
|---|---|---:|
| Closest approach | Smallest tip-to-opening distance during any lifted tick | 14 |
| Longest hold | Most consecutive lifted ticks | 57 |
| Briefest hold | Fewest consecutive lifted ticks | 55 |
| Small prediction error | Smallest stream median of tip errors during checks while lifted | 25 |
| Large prediction error | Largest such median | 1 |

The camera views at right are the robot's inputs. The large spectator view at left was unavailable to the program. Distances, native lifts and comparisons to the camera estimate were recorded separately by the evaluator. Low position error does not determine the rotation of the crossbar or the likelihood of assembly.
