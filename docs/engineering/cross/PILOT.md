# Can one controller reach all three tasks?

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

**Engineering pilot only.** We stopped the proposed parameter comparison before registration. The development rehearsal used 36 additional attempts on familiar starts. No candidate from here enters the [autonomous discovery experiment](../../pilots/discovery/README.md).

The previous [peg experiment](../joint/grip/README.md) held the task fixed. Here the robot gets a different job. It must fill a recess in a board, mount a frame and hang a wrench, or put two wooden parts into a ring. This page documents development checks on a human-designed starting program.

## What the tasks share

Every object uses the same [motion function](../../../engineering/cross/motion.py). Measure an object, choose a pair of faces, approach, pinch, lift, carry, align, insert, release and withdraw. If another part is required, use the expected or remeasured assembly as the next target. One program can combine different choices for the first and second objects.

We supplied the [geometry](../../../engineering/cross/geometry.py), the object order, allowed contact surfaces, mating relations, search ranges, action schedule and camera fitters. The [compiler](../../../engineering/cross/program.py) emits standalone Python for a fresh isolated worker. The program can see joint measurements and the calibrated RGB-D views. Grasp contacts and object coordinates from the simulator stay with the evaluator. The [observer](../../../engineering/cross/signals.py) repeats the public calculation and checks that every command agrees with the isolated program. Finger separation is evidence for a grasp. It can be wrong.

| Task | Geometry supplied to the program | What must be measured |
|---|---|---|
| ProceduralKits | Thickness, square cell spacing and clearance | Loose outline, accessible faces, matching empty socket and rotation |
| Three Piece Assembly D2 | Fin, foot, ring, roof and knob dimensions | Poses of three red wooden parts and the possible slot directions |
| ToolHang | Handle, shaft, hook and wrench dimensions | Stand rim, handle frames and the position of the assembled hook |

These are the existing [procedural kit variant](../../../src/evaluator/kits.py), [D2 port](../../benchmarks/ASSEMBLY.md) and robosuite ToolHang. The fixed time allowance is 200 commands for the kit and 408 commands per operation for the two longer tasks. The latter use 816 of the 1,000 available commands. Changing a program does not buy additional commands. Both simulators run at 20 Hz.

## Check the closing axis before searching

The previous [shared prompt](../../../src/evaluator/prompts.py) describes fingers that close along local Y. The robot models use different tool frames. We projected the line between the two finger references onto the wrist axes at three development resets per task. The [measurements](../../../engineering/cross/calibration.json) show the same axis at all three starts.

| Robot model | Finger separation in the local tool frame | Vertical reference |
|---|---|---|
| ManiSkill Panda | Y | The finger link origins are 45 mm behind the tool center. These are link origins. |
| robosuite Panda on both tasks | X | The centers of the contact pads are 3.6 mm behind the tool center. |

The new compiler maps a physical grasp to the correct actuator frame. The old prompt and historical results are preserved for reproduction. A second issue affects early images. The ToolHang frame grip starts around 41.5 mm above the table and falls to about 12.3 mm after six commands. The measured insert on D2 drops about 1 mm and the loose kit piece stays near the same height. A program can choose when to look.

Run the diagnostic from the project root after [installation](../../DEVELOPMENT.md#install). Omit the loop to verify only the stored rows without simulation.

```sh
uv run --locked --offline python -m cross.calibration --verify
for task in kits assembly hang
do
    uv run --locked --offline python -m cross.calibration --task "$task" --verify
done
uv run --locked --offline python -m pytest -q -o addopts= tests/test_cross_motion.py
```

## What influenced the design

We inspected camera frames on development seeds 0, 1 and 17, measured arm response and replayed variants of the shared program. In [41 development attempts](../../../engineering/cross/pilots.csv) the task code and settings were still changing. The kit tests succeeded on two of eight starts. The D2 tests succeeded on two of three. All 30 ToolHang attempts used the **same** start, seed 17. Twenty-four seated the frame at some point, 14 lifted the wrench and none hung it. The two counts can overlap.

A missed second pickup can follow an earlier error. In one ToolHang trajectory the elbow hit a joint limit during withdrawal from a seated frame. Shorter withdrawal and a different return pose let the robot reach the wrench. This observation influenced our proposed edits to the transition between operations. We set these ideas aside when switching to autonomous discovery.

The pilot table preserves the session labels, provisional settings, commands, elapsed seconds rounded to hundredths and private event summaries. Those runs used 27,250 commands and about 568 summed episode seconds. Early versions used 720 commands on the long tasks. The pilot counts omit engineering probes and software tests. These exploratory logs cannot reproduce each old development build. They supply no evidence of improvement by the optimizer. None of the development seeds enter the new experiment.
