# From a DeepSeek reply to a robot action

> [Текущая инструкция](REPRODUCE.md) · [Карта папок](STRUCTURE.md) · [Результаты на русском](RESULTS_RU.md)
>
> Examples below use the original experiment paths. From the project root, run `python3 lab.py --prepare` and then `cd .git-local/lab` before using those commands. Return to the main checkout to edit files or commit changes.

[All documentation](README.md) · [Step through both StackCube clips together](stackcube.html) · [Watch a stalled peg recover](engineering/rewind/index.html?case=2/319086487&move=22#examples)

**The Python program drives the arm during an attempt.** Between attempts DeepSeek can write Python or suggest settings for a compiler. The search evolves the program. The model weights stay fixed. You can follow this tour from a checkout without a GPU, a model key or a running simulator.

The [fifth pilot](#13-inspect-the-moment-of-a-self-check) follows a self-check from a program to the next model input. For the autonomous loop, [start with a full program](#9-let-the-model-choose-the-whole-algorithm) or [see how a forecast changes the next request](#11-check-the-motion-the-model-predicted). The first sections explain the older structured search.

Start with two short clips of the same StackCube layout. Watch the fingers at the end of [the parent program](benchmarks/search/stack-4-scene-3.mp4) and [its edited child](benchmarks/search/stack-5-scene-3.mp4). Both carry the red cube over the green one. Only the child commands a release in time. The large image is for the viewer. The program sees the two camera views on the right, plus their depth and the robot's joint measurements.

## 1. Follow one command

Open [`search/program.py`](../src/search/program.py) at `DRIVER`. This is the part we wrote. DeepSeek supplies four functions that run in order.

| Generated function | What it does in the successful StackCube program |
|---|---|
| `perceive` | Find the two cubes in the color and depth images. Store their positions in `mem`. |
| `grasp` | Approach the red cube, descend, close the fingers and lift. |
| `transport` | Move above the green cube while holding the red one. |
| `place` | Lower the red cube, open the fingers and withdraw if time permits. |

The driver calls one function per command, 20 times per simulated second. All four have the same interface.

```python
action, done = _phases[_phase](obs, _memory, _tick, _cycle)
```

* [`obs`](../src/evaluator/policy.py) contains joint positions, velocities, camera images, depth and calibration. [`robot.move`](../src/evaluator/robot.py) converts a desired tool pose into **one** bounded command. The first six numbers control translation and rotation. The seventh controls the gripper.
* `_memory` is the same dictionary across phases of one attempt. A fresh worker starts each new attempt with empty memory.
* `_tick` counts commands within this phase from zero. When `done` is true, the current action still executes. The **next** command starts the next phase at tick zero. Finishing `place` returns to `perceive` and increments `_cycle` if the episode continues.

**Who decides success?** [`run_candidate`](../src/evaluator/sandbox.py) starts an isolated [worker](../src/evaluator/_worker.py) that runs `act(obs)`. The host [validates the seven numbers](../src/evaluator/policy.py), steps the simulator and checks `info["success"]` in [`run_episode`](../src/evaluator/rollout.py). Even the last allowed command can win. The phase flag `done` only changes the driver's next call. The evaluator keeps simulator poses, contacts, seeds and state hashes outside the worker.

### Why command 44 matters

The saved source uses explicit tick limits. Counting the transition actions gives these **one-based command numbers** on layout 3.

| Phase | Parent, slot 4 | Child, slot 5 |
|---|---:|---:|
| `perceive` | 1 | 1 |
| `grasp` | 2–32 | 2–26 |
| `transport` | 33–41 | 27–33 |
| `place` | 42–50 | 34–44 |
| First scheduled release | 54, beyond the limit | 44, executed |
| Simulator outcome | Time ran out | Stack succeeded |

For the child, `place` tick 0 is command 34. At tick 10 it returns `(robot.gripper(robot.OPEN), False)`. The simulator reports success on that very command even though the function returned `False`. The parent would need 12 ticks before release, starting at command 42. The task ends at 50. The edit also lowered the grasp by 5 mm and changed other heights, so this example cannot isolate the effect of timing alone.

## 2. Follow one edit

A **slot** is one chance to propose a program. An **episode** is one attempt on one layout. Each program here ran six episodes, each with up to 50 commands. The first two programs were independent starting points, called founders. The winning lineage was `1 → 3 → 4 → 5`.

For a single search, read [`search/engine.py`](../src/search/engine.py) from `advance`. Follow these calls for the edit from slot 4 to slot 5.

1. **Pick the parent.** [`population.select`](../src/search/population.py) samples from the best distinct behaviors, with higher weight on higher ranks. The seed and slot fix the draw. Slot 4 became the parent.
2. **Ask for code.** `_request` uses [`model.request`](../src/search/model.py) to combine the task, programming interface, parent code and trial feedback. `_response` records the request before calling [DeepSeek](../benchmarks/deepseek.py) or reading a saved reply. The model can see that the parent carried the cube and ran out of steps.
3. **Check the reply.** `_prepare` calls [`program.validate`](../src/search/program.py). A [parser](../src/search/_check.py) checks syntax and permitted functions. The host adds the driver. Invalid replies and duplicate syntax consume a slot without running the simulator.
4. **Try the child.** [`evaluation.run_trials`](../src/search/evaluation.py) evaluates the program on the same six starts. The [monitor](../src/search/monitor.py) estimates approach, pinch, lift and carry from public sensors. These estimates can help rank failures.
5. **Keep useful behavior.** [`population.archive`](../src/search/population.py) ranks this run by wins, then progress on valid failures, then earlier slot. Slot 4 had six carries worth 900 points each. Slot 5 won all six and had zero failure points. Six wins beat zero. Slot 6 changed the code but repeated every action and result, so the archive kept slot 5.

### Read the evidence without running generated code

From the repository root, this reads the [saved transcript](benchmarks/search/stack.json) as data with the Python standard library. The list starts at index zero. Slot numbers start at one.

```bash
python3 -I -S - <<'PY'
import json
from pathlib import Path

run = json.loads(Path("benchmarks/search/stack.json").read_text())
print("slot  parent  wins  progress  behavior")
for turn in run["turns"]:
    d = turn["decision"]
    print(f'{d["slot"]:4}  {str(d["parent"]):>6}  {d["successes"]:4}  '
          f'{d["progress"]:8}  {d["behavior"][:10]}')
child = run["turns"][4]
print(child["decision"]["trials"][run["config"]["scenes"].index(3)])
source = child["generation"]["source"]
print(source[source.index("def place("):])
PY
```

Look for the same `behavior` prefix on rows 5 and 6. The archive compares the full digest of actions and outcomes across the six layouts. To inspect the entire reply, print `child["generation"]["source"]`. Keep generated source as text. Use the [isolated evaluator](DEVELOPMENT.md#isolated-candidates) for execution.

The compact transcript stores a fingerprint in `request`, the reply in `generation` and scored observations in `decision`. After a [local reproduction](DEVELOPMENT.md#reproduce-a-search), open `runs/stack-search/slots/0005/` to see the full `request.json`, `response.json`, assembled `program.py` and action log `3.json`. The [checkpoint](../src/search/logs.py) records which programs survived.

## 3. What changes in a research experiment?

| Question | Where to read |
|---|---|
| How do I run several development searches under a budget? | [`experiments/runner.py`](../studies/experiments/runner.py) reads a [design](../studies/experiments/configs/stack-replay.json), runs searches and compares checkpoints on separate development layouts. A tie favors the earlier checkpoint here. |
| How did we compare five methods? | [`study/design.py`](../studies/study/design.py) fixes budgets and layouts. [`study/searches.py`](../studies/study/searches.py) reuses the request and validation code inside its own loop. [`collection/pool.py`](../src/collection/pool.py) runs different layouts of a fixed program in parallel. |
| Which code reaches the test set? | [`study/workflow.py`](../studies/study/workflow.py) compares the leaders after slots 5 and 10 on 20 validation layouts. A tie favors the later eligible checkpoint. The [saved choices](../studies/study/selection.json) precede scoring on 100 test layouts. |

The original study asks **which function should change?** [`rules.review`](../src/search/repair/rules.py) finds the earliest phase blamed on at least two layouts. If that phase is `place`, the geometry rule can redirect the edit to `grasp` when it predicts the fingers would obstruct insertion and another grip would clear the fixture. It takes at least two supporting layouts and a strict majority of placement failures. This changed [one decision in the main study](studies/report/results/README.md). The StackCube example predates this rule.

## 4. When a perception repair takes over

The [branch experiment](engineering/guard/README.md) asks **when should a replacement function run?** It starts with programs that can already insert the peg and sometimes raise an exception. Only `perceive` can change. The three motion functions keep their original bytes, though different values in `mem` can still change their actions.

* [`requests.bodies`](../engineering/guard/requests.py) prepares two instructions for each parent. **Open** runs the replacement everywhere. **Focused** runs it only when the first camera observation lacks a default target for the hole. [`Search.repairs`](../engineering/guard/collect.py) gets four replies per instruction from the same parent. A reply never becomes the next prompt's parent here.
* [`branch.restrict`](../engineering/guard/branch.py) combines both definitions. On the first command, the driver checks [`robot.landmarks(obs, 'peg')`](../src/evaluator/vision/peg.py). If the estimate or its target is absent, it swaps in the replacement for the whole episode. It makes this choice before any exception and keeps it through retries.
* [`planning.gate` and `choose`](../engineering/guard/planning.py) require fewer faults and every original win on the same eight diagnostic starts. Among eligible replies they prefer more insertions, fewer faults, then the earliest reply. Otherwise they keep the parent. [Assessment](engineering/guard/RESULTS.md) uses 680 different layouts shared by all 14 parents.

**Why are there five rows of scores for two prompts?** [`planning.deploy`](../engineering/guard/planning.py) includes the parent, Open and Focused plus two controls. **Post** puts the selected Open edit behind the guard. **Wrapped** guards all Open candidates before selecting among them. Comparing these rows helps distinguish the effect of the guard from the effects of selection and new model replies.

**Try to predict the result.** On [program 21, layout 456](engineering/guard/index.html?study=main&slot=21&layout=456&round=1&arm=open#examples), both visual estimates were available. Which function will Focused run?

<details>
<summary>Check the decision and inspect the two functions</summary>

The guard keeps the [original](engineering/guard/videos/0021-parent.py.txt). It overwrites the default target with a second estimate. The [Open edit](engineering/guard/videos/0021-open.py.txt) tries the second estimate only if the default is missing. Open inserted at command 100. The original and guarded programs missed. Putting the very same Open edit behind the guard also blocked this gain. [Watch the comparison](engineering/guard/videos/0021-0456.mp4).

</details>

This explains why the project counts **faults, completed misses and native successes** separately. Focused cleared all 701 exceptions on the new panel. Every one became a completed miss. A [separate earlier edit](engineering/guard/case/README.md) did recover two insertions on its own panel.

## 5. When a movement takes over

The [rewind study](engineering/rewind/README.md) starts later in the attempt. The robot is already holding the peg. Its camera sees the opening. The arm is asking to move forward, yet the tip barely advances. Is there still a way to insert it?

Open [program P02, scene 319086487](engineering/rewind/index.html?case=2/319086487&move=22#examples). Both recordings start at the warning. Try the wrist camera view, step forward six commands and then play to the end. You can also open the [original](engineering/rewind/videos/p02-319086487-original.mp4) and [selected movement](engineering/rewind/videos/p02-319086487-move22.mp4) separately.

| Commands | What happens | Where to look |
|---|---|---|
| 1–38 | The [original program](engineering/rewind/programs/02.py.txt) grasps the peg and carries it to the opening. A separate observer checks the grip and tracks the tip. | [Public camera observer](../engineering/wrist/advance_signal.py) |
| 39–43 | All five commands request at least 10 mm of forward motion. Across six frames the fitted tip advances at most **3.77 mm**. The first warning becomes available after command 43. | [Measurements](engineering/rewind/results/warnings.json) and [warning rule](../engineering/rewind/motion.py) |
| 44–49 | The original keeps trying its placement routine. The replacement aims 34.3 mm back while correcting the tip's position and angle. | [Target and continuation](../engineering/rewind/motion.py) |
| 50–60 | The replacement drives forward. It first gets closer than at the warning on command 53 and succeeds at 60. The original times out at 100. | [Matched distance plot](engineering/rewind/index.html?case=2/319086487&move=22#choice) |

**Why does the plot say 97 mm when the tip is already at the opening?** The camera estimates distance from the entrance. The plot measures distance to a successful insertion deeper in the hole. Only the evaluator knows that second distance. Here it rises to 137 mm after six replacement commands. Rejecting that movement for losing ground would miss the insertion.

**How did the system choose this movement?** [Development search](../engineering/rewind/run.py) replays each of 40 stalled histories, checks every command and simulator state through the warning, and then tries the same 32 alternatives. Two are simple comparisons. [Ranking](../engineering/rewind/scoring.py) picks one of the other 30 from the number of completed insertions. Move 22 won on 10 histories. Across all movements, 16 histories had a solution.

**Does it rewind on a new layout?** No. The [compiler](../engineering/rewind/deploy.py) packages the original program, observer and selected movement into one robot program. Each command comes from the current observations and the program's history. A qualifying warning lets it switch once. The [one-pass check](engineering/rewind/FORWARD.md) compares that controller with the measured trajectories. DeepSeek supplied the earlier programs. The numerical search made this choice without another model call.

On [ten programs that never supplied search examples](engineering/rewind/index.html#transfer), the fixed switch turned 61 timeouts into insertions. The three original wins had no warning, so the robot left them alone. Look at [the program totals](engineering/rewind/results/controllers.csv) to see why it matters which program brought the peg to the hole. P15 recovered on 18 of 19 warnings. P14 recovered on none of 21. [Compare them on the same layout](engineering/rewind/index.html#contrast) and select **+12 commands** to check contact between the wrist camera assembly and the fixture.

Now [switch to the other P02 example](engineering/rewind/index.html?case=2/334221528&move=22#examples). Move 22 fails. Pick move 5 to see a success. This is why the study separates trying many movements on known failures from applying a single choice to new layouts.

## 6. Change the grip and alignment together

In the [new peg search](engineering/joint/README.md), DeepSeek chooses **13 numbers**. Our compiler puts them into a working program, and a numerical search tries variations. The program can still use the recovery from section 5.

Open [group 1, position 1](engineering/joint/index.html?group=1&method=joint&slot=1#group). This was the first [DeepSeek proposal](engineering/joint/results/strategies.json). The prompt already told the model that combining a clearance grip and a wrist measurement had worked on one program. Here is how its choices become robot commands.

| Proposed settings | Effect in this program |
|---|---|
| `rear_pct=54`, `floor_mm=18`, `height10=2` | On a peg that measures 200 mm long, pinch 54 mm behind the center and 0.2 mm above it. The initial setting would put the pinch 30 mm back. The lower limit of 18 mm has no effect in this example. |
| `gap_mm=40`, `via_mm=82`, `carry=14`, `settle=18` | Carry the peg toward a waypoint 82 mm above the approach pose, then descend so the tip aims 40 mm short of the opening. The two movements get 14 and 18 commands. |
| `looks=1`, `lead=6`, `side10=0`, `up10=0` | Just before command 72, use a fresh wrist image to check how the peg sits between the fingers. If the fit succeeds, update the hand target immediately. Keep the estimated opening center unchanged. |
| `ramp=12`, `extra_mm=6` | From command 80 to 91, move the target progressively inward until the peg center aims 6 mm beyond the front face. |

These are scheduled commands assuming valid estimates and no early exit or recovery. A target can differ from the pose the robot actually reaches. The simulator scores the physical result.

The [compiler](../engineering/joint/policy.py) makes the program. The [mutation rules](../engineering/joint/evolution.py) decide what to vary next. Compare [position 1 in joint search](engineering/joint/index.html?group=1&method=joint&slot=1#group) with [position 3 in one-stage search](engineering/joint/index.html?group=1&method=staged&slot=3#group). They reach the same proposal, which inserted 13 times on 16 layouts. The initial program inserted zero times on those layouts. By position 3 the joint search has also tested two variations.

The first variation scored only 2/16. The second scored 12/16. A later mutation of that second variation changed the pinch, the carry duration and the sideways correction together. [Position 12](engineering/joint/index.html?group=1&method=joint&slot=12#group) scored **14/16 on screening**, **26/32 on validation** and **104/128 on the unseen test**. Only the first two scores influenced the search.

The [extra tuning round](engineering/joint/index.html#refinement) drew on ten such winners, a strong previous program and four more DeepSeek suggestions. The numbered buttons there lead back through the changes to each program.

## 7. Follow a correction before the push

Open [layout 91 in the timing viewer](engineering/joint/index.html?timing=91#paceInspect). The first 81 commands are identical between the parent and the version that learned when to push. They start with [trial 14](engineering/joint/index.html?trial=14#refinement), the challenger chosen in the extra tuning round.

Two decisions can change what happens next.

1. **Find a target.** The robot normally recognizes the opening from four edges or the bottom edge. If it still has no target on the first frame, the [opening repair](../engineering/joint/aperture/fit.py) gets more chances while the arm is busy picking up the peg. On [layout 175 in the original panel](engineering/joint/index.html?opening=175#rayEvidence), the first image wasn't enough. Use the numbered buttons to see what the camera picked up later.
2. **Choose when to push.** The [timing code](../engineering/joint/pace/controller.py) uses the current arm position and the last estimate of the peg in the fingers. It calculates how far the tip seems to be from the desired axis. With at least 9 mm of error in either direction, it tries another wrist image and can spend up to eight commands correcting the pose before pushing. If that still leaves a large error, the program has to push by command 90 to leave time for the rest of the movement.

On timing layout 91, start with **Before**. The first estimate puts the tip 25.6 mm sideways from the desired axis. Select **82**. The wrist measurement succeeded. Even after that measurement and a small change in aim, the estimated error was 24.8 mm. It fell to 15.3 at command 83, 9.2 at 84 and **5.5 mm at 85**, inside the new 8.1 mm tolerance. The robot started its push at 85 and completed the insertion at 94. The parent pushed at 82 and ran out of time.

Now try [layout 400 at command 83](engineering/joint/index.html?timing=400&decision=83#paceInspect). The tip appeared to be 5.7 mm off axis. The robot pushed, but the peg did not go deep enough. The parent succeeded. This was the only lost win relative to the parent across 1,024 layouts. The target estimate and the physical result can disagree.

For both timing layouts, you can jump to the matched videos and pause at the first changed command. The simulator used the same starting state and initial public images within a pair. It scored insertion from the actual physics. [The timing panel](engineering/joint/pace/README.md) has its own layout numbers. Its layout 91 and the original panel's layout 91 are different starts.

The executable [validation winner](engineering/joint/pace/results/preferred.py.txt) contains the entire controller. The [reproduction guide](engineering/joint/REPRODUCTION.md#export-and-execute-the-chosen-controllers) shows how to export and run it without an API key.

## 8. Choose where to grip

Open [pickup layout 163](engineering/joint/grip/index.html?mode=double&layout=163#caseDetail). The original program never registered a grasp. The new one grasped the peg on command 31, lifted it on 37, reached the opening on 86 and finished on 94. You can [watch both attempts](engineering/joint/grip/index.html?mode=double&layout=163&movie=2&step=31#movies).

Here is the decision in the [exported program](engineering/joint/grip/results/preferred.py.txt). The search selected these numbers using separate training and validation layouts.

1. **Measure once.** The [camera routine](../engineering/joint/grip/controller.py) estimates volume from length, width and height. It also measures how far the arm would reach to use the original pickup. Both measurements use the initial view.
2. **Choose a pickup.** On this layout, the estimated volume is 380 cm³. That misses the first cutoff of 460. The planned reach is 804 mm, over the second cutoff of 790. The robot chooses [slot 19](engineering/joint/grip/index.html?slot=19#search). A peg that passes both cutoffs takes the first branch.
3. **Run it.** Slot 19 grips 45 mm behind the measured center instead of 58 mm and lifts 92 mm instead of 100 mm. Pinch height, lift duration and the later control code stay fixed. New camera images can still change how the later code acts.
4. **Test what mattered.** Expand “Restore one original setting” at the bottom of the layout card. Restoring the old grip point loses this insertion. Restoring only the lift height still succeeds. The [comparison across all 359 switches](engineering/joint/grip/index.html#fields) checks how often each effect occurred.

Now inspect [layout 493](engineering/joint/grip/index.html?mode=double&layout=493#caseDetail). Its reach of 791 mm just passes the threshold. Both programs grasped the peg and reached the opening, but only the original finished. The rule changed a pickup that already worked.

The [calibration table](engineering/joint/grip/index.html?calibration=19#calibration) explains why the search kept both pickups. Using slot 19 everywhere lost 12 insertions on balance. Switching on the two camera measurements gained 14. These numbers come from the layouts used to learn the thresholds. The [fresh test](engineering/joint/grip/README.md#what-did-we-compare) measures whether that choice generalized.

## 9. Let the model choose the whole algorithm

The first [discovery experiment](pilots/discovery/README.md) removes the fixed phase driver. There is no required grasp, transport or release function. The model even chooses what to measure. To follow one complete update, open the [ninth assembly request](pilots/discovery/index.html?task=assembly&arm=transfer&turn=9&v=1&i=3#loop). Expand the prompt in the code section to see exactly what DeepSeek received.

1. **Start from evidence.** The [prompt builder](../pilots/discovery/prompts.py) includes the task contract, local record, latest program and current training leader. In this example the leader was `assembly-transfer-08.0`. With access to other tasks DeepSeek also received a peg example. Its `TRANSFER` comment credits the local assembly program.
2. **Inspect the generated algorithm.** In [the source panel](pilots/discovery/index.html?task=assembly&arm=transfer&turn=9&v=0&i=3#source), switch between the new text, previous leader and peer example. The model proposed gripping the fin or the foot. The [binding code](../pilots/discovery/program.py) sets `V`, gives each episode an empty `mem` dictionary and attaches a recorder. It leaves motion decisions inside the generated functions.
3. **Observe an action.** Jump to [frame 89](pilots/discovery/index.html?task=assembly&arm=transfer&turn=9&v=0&i=3&panel=train&scene=3&frame=89#replay) and click the code button under the revision. The camera check ran seven times. An instrumented copy reproduced the actions and identified the corresponding `return`. The previous program had already lifted the part, contrary to the model's diagnosis.
4. **Identify the feedback boundary.** [The simulator wrapper](../pilots/discovery/sensors.py) keeps a short sample of the hand pose, finger opening, measured values and errors. It excludes the true object states and progress flags. The [second worker](../pilots/discovery/probes.py) must reproduce all executed commands to supply the model's measurements. See [a reading that was overwritten](pilots/discovery/index.html?task=peg&turn=5&v=0&i=0#signals). [Additional measurement reports](pilots/discovery/EXECUTION_RU.md) are an option for future searches.
5. **See how selection differs from revision.** The [ranking functions](../pilots/discovery/evolution.py) choose the next training leader from the six shared starts. Only after generation do 16 fresh layouts select a winner for each pool. Version 1 won this choice. The [new test scene](pilots/discovery/index.html?task=assembly&arm=transfer&turn=9&v=1&panel=test&scene=26&frame=941#replay) was unavailable at both decisions.

The [lab runner](../pilots/discovery/lab.py) connects generation, simulation, feedback, selection and testing for independent experiments. A [plan](pilots/discovery/LAB_RU.md) costs no calls. Check the completed pilot with `python3 -I -S discovery/check.py` from the repository root.

## 10. Follow one claim into a robot command

The [second pilot](pilots/lessons/index.html) asks what a coding agent should learn from a past trial. There are three separate questions. Did the model cite an example, did its program implement the proposed change, and did the change help?

1. **Find the source.** [The source selector](../pilots/lessons/source.py) uses training attempts from the first pilot. In [one Kits comparison](pilots/lessons/index.html?repeat=2&donor=2#source) a deeper close coincided with one success. On another layout both versions missed. The [memory builder](../pilots/lessons/memory.py) gives one arm a description and the other a reviewed hypothesis of the same length.
2. **Read the new program.** In [the second peg search](pilots/lessons/index.html?task=peg&repeat=2&arm=lesson&turn=4#program), open the model reply. It says that version one closes 8 mm lower. The [parser](../pilots/lessons/contrast.py) records a valid reference and a forecast of higher success. Neither changes the score.
3. **Check the first close.** Open [scene zero at command 10](pilots/lessons/index.html?clip=1&frame=10#watch). Both versions issued the first closing signal at the same measured height. [The command audit](../pilots/lessons/diagnostics.py) checks every output through that command. The first different command was 26, when [the isolated probe](../pilots/lessons/probe.py) saw a version test at line 194. The line controls orientation. The [case notes](pilots/lessons/OBSERVATIONS_RU.md) show all six pairs.
4. **Read the outcomes.** [Training and selection comparisons](pilots/lessons/results/transfer.csv) measure each switch inside the generated program. [The six test pairs](pilots/lessons/results/pairs.csv) compare whole searches. The [standalone checker](../pilots/lessons/check.py) reads source text, verifies the first paired requests differ only in their memory block and reconstructs the twelve choices and paired scores. Run `python3 -I -S lessons/check.py` from the repository root.

The [prospective feedback](../pilots/lessons/feedback.py) was computed from the archived actions after search ended. It exposes motionless arm commands and exact equality through the first closing signal. The model never saw this message in the pilot.

## 11. Check the motion the model predicted

The [third pilot](pilots/intent/README.md) gives DeepSeek a way to ask a quantitative question about its own program. Follow a change to the approach in the first peg search.

1. **Find a counterexample.** The [third program on two layouts](pilots/intent/index.html?clip=7&frame=20#watch) never closed the hand on the left. On the right the same Python code had already raised the peg by step 20. The [fourth reply](pilots/intent/index.html?task=peg&repeat=1&arm=audit&turn=4#program) claims the earlier program never closed the gripper.
2. **Read the forecast.** The comment `# EXPECT: close_step down 20.000` commits to a mean change of at least 20 steps earlier. [`intention`](../pilots/intent/measure.py) reads the comment before the Python body. The browser lets you compare the generated code with the previous version. The forecast itself compares two variants **inside** this new program.
3. **Check the numbers.** [The two variants](pilots/intent/index.html?clip=0&frame=8#watch) issue the first negative finger command on steps 14 and 8. [`sample`](../pilots/intent/measure.py) uses the command index starting at zero. [`verdict`](../pilots/intent/measure.py) subtracts V=0 from V=1 on every layout with both measurements. Six differences of −6 give `short`. An execution error would remove that pair from this calculation while still counting as failure for selection.
4. **Inspect the next request.** [`blocks`](../pilots/intent/messages.py) builds two texts of equal token count from the same history. Only one goes to DeepSeek. The [sent message](pilots/intent/index.html?task=peg&repeat=1&arm=audit&turn=4#feedback) shows the six pairs. The [fifth program](pilots/intent/index.html?task=peg&repeat=1&arm=audit&turn=5#forecast) changes the target to six steps later. It reaches the new threshold on all six starts. The experimental variant lifts no peg.
5. **Follow the score.** [`study`](../pilots/intent/study.py) keeps selection separate from feedback. See the [twelve decisions](pilots/intent/receipts/choices.json) and [test results](pilots/intent/index.html#results). [`forecast_effects`](../pilots/intent/progress.py) compares hand movements with the evaluator's private object events after testing. Those events cannot change any score or request.

6. **Check the selection again.** [The complete rerun](pilots/intent/index.html#repeat) reproduced the common action sequence on every layout. Differences in when a process stopped would have changed [one of twelve choices](pilots/intent/affinity/choices.csv). The [CPU comparison](pilots/intent/AFFINITY_RU.md) used the same 77 recorded training episodes twice per processor. It left the selected programs unchanged.

Read the [case notes](pilots/intent/OBSERVATIONS_RU.md) or [repeat the comparison](pilots/intent/REPRODUCTION.md). The [checks on four tasks](pilots/intent/ARCHIVES_RU.md) use earlier programs to ask whether a lift of the hand indicates a lift of the intended object.

## 12. Trace which parent the agent revised

The [fourth pilot](pilots/retention/README.md) lets both calls in a pair inspect the same archive. The intervention fits on one line. The agent can ignore it, combine examples, or try a different algorithm.

1. **Find a disagreement.** [The archive builder](../pilots/retention/archive.py) checks 142 historical continuation decisions and keeps the first occurrence of each distinct alternative program. [The signal H](../pilots/intent/markers.py) measures a rise of the hand with stable finger opening. Its inputs are grip commands and readings derived from the robot's joints.
2. **Compare the two prompts.** Open [case 4, run 1, D](pilots/retention/index.html?case=4&repeat=1&letter=D#programs) and choose «Запрос». Switch to C in the same round. [The builder](../pilots/retention/messages.py) changes only the suggested parent at the end. [The runner](../pilots/retention/study.py) saves both replies before simulating either. [The exposure table](pilots/retention/results/calls.csv) contains the shared context hash, two identifiers and token counts.
3. **Inspect an actual transfer claim.** In D open the disclosure about X, then choose «Пример X». [The fragment checker](../pilots/retention/transfer.py) finds rotation code unique to the donor among the programs shown. A suggestion, a text match and a matching sequence of commands provide different evidence.
4. **Compare variants.** [Three versions of one response](pilots/retention/index.html?case=5&repeat=1&letter=C&panel=fork&change=next&scene=6#contrast) all raised the peg, but only two brought the tip to the hole. The agent could see the hand signal and its own flag. Both gave the same value in this example. [The calculations](../pilots/retention/variation.py) keep missing measurements separate from zero.
5. **Follow the final decision.** [The selector](../pilots/retention/credit.py) chooses each winner using training and selection scenes. Compare [frozen choices](pilots/retention/receipts/choices.json) with [paired test results](pilots/retention/index.html#test). In the second deployment rule an archived policy can still be used. The four interrupted selection episodes were charged as faults. [A sensitivity study](pilots/retention/INTERRUPTION_RU.md) checks which choices could change.
6. **Follow an observation into the next request.** [C.0 and E.0](pilots/retention/index.html?sample=4.1-C.0-E.0-5#feedback) have identical timing summaries. Use «Открыть исходный запрос» to see what the model received. [Feedback](../pilots/retention/feedback.py) reads the sent messages. [Repack](../pilots/retention/repack.py) changes only the examples offline. [Exposure](../pilots/retention/exposure.py) connects those saved choices to evaluator events after selection. The alternatives never drove the robot.
7. **Run one program.** [The reproduction guide](pilots/retention/REPRODUCTION.md) shows how to take a particular controller to a fresh layout. The [demo command](../pilots/retention/demo.py) verifies the source and variant, runs in isolation and plays back the actions for a video. It never requests a replacement from DeepSeek.

## 13. Inspect the moment of a self-check

[Open assembly search 7 at step 45](pilots/contrast/index.html?case=7&v=D.0&phase=fork&i=3#hand). The agent chose to treat the gap between the fingers as evidence of a grasp. The plots show why a single reading can mislead it. Move the slider ten steps to the right. Then click the button for request 39 to see the observations available to the next revision.

1. **DeepSeek sets the test.** In [the prompt](../pilots/contrast/messages.py) we ask for two signals. The model decides what physical behavior it wants to change and which observation would count as evidence. In reply 38 the model chose the interval 5–75 mm for the finger opening and used an observation after the hand had risen by 30 mm. It also chose the motion and wrote the entire program.
2. **The program reports.** [The parser](../pilots/contrast/signals.py) reads `trace(255, r, e, ...)` from an isolated copy with matching actions. The first positive `r` was at step 40. The first positive `e` strictly later, called L, was at step 45. A reported 0 means the program checked and found no evidence. A question mark leaves the value unknown.
3. **Check the physical observation.** The finger gap was 79 mm at step 40, 53 mm at step 45 and 3 mm at step 55. The simulator recorded no grasp of the first part during this episode. The simulator's contact information stays out of the model input. The [observations used for this plot](pilots/contrast/results/hand_windows.csv) come from joints and commands.
4. **Inspect the next request.** In [message 39](pilots/contrast/index.html?case=7&slot=39#evidence) the local alias of D.0 is C.0. Select scene 3. The summary contained 45, while the detailed observation times were 0, 40, 99, 158 and 1,000. The model had to reason across that gap. Its next reply assumed that all three variants had lifted the part. The other two variants had reported no explicit check after their trigger.
5. **See how selection works.** [The election](../pilots/contrast/credit.py) uses native completion, faults and a fixed tie order on separate validation layouts. A program cannot win by printing a favorable diagnosis. The [recorded choices](pilots/contrast/receipts/choices.json) predate the final evaluations.

The [offline supplement](pilots/contrast/TELEMETRY_RU.md) shows how the model could receive the three observations on its next turn. The [saved projections](pilots/contrast/results/around.json) show the proposed payload for every eligible request. No generation received this change.

**Follow any recorded action.** The [goal inspector](pilots/contrast/index.html?case=6&v=G.0&phase=test&i=38&step=320#goal) shows the native conditions after step 320 and the code that chose action 321. [Timeline construction](../pilots/contrast/goals.py) leaves geometry blank before the first action and commands blank after the last. The [cap example](pilots/contrast/cap/episode.mp4) was selected after reviewing all assembly records.

**Trace a failed measurement.** In [request 47](pilots/contrast/index.html?case=1&slot=47#sense), the extra feedback would have shown the preceding controller repeatedly calling tracking and getting an empty answer. The [camera status projection](../pilots/contrast/availability.py) uses public helper results from training only. The [separate replay](../pilots/contrast/refit_run.py) records where the original tracker returned. Those internal measurements are reserved for analysis.

**Check what transferred.** The [diagnostic classifier](../pilots/contrast/decode.py) uses public hand observations and fits only on training layouts. Its [independent verifier](../pilots/contrast/transfer.py) joins the first hold to the physical object at the same instant, and recomputes all Brier scores from the stored predictions. [Switch tasks in the viewer](pilots/contrast/index.html#transfer), [compare both predictions on one recording](pilots/contrast/index.html?case=7&v=D.0&phase=validation&i=1#probe) or inspect the [first hold in search 7](pilots/contrast/index.html?case=7&v=D.0&phase=fork&i=3&step=174#goal). The classifier and simulator labels are analysis tools only.

## Where to go next

* **Read results** in the [study index](RESULTS.md). Each row links to the question, evidence and interpretation.
* **Check the saved decisions** with the [offline commands](#offline-checks) below. They use the installed [project environment](DEVELOPMENT.md#install) and make no provider calls.
* **Run the simulator** with the [recorded StackCube replies](DEVELOPMENT.md#reproduce-a-search) or the [small repair rehearsal](engineering/guard/REPRODUCTION.md#rehearse-the-repair-loop-without-a-key). Both require the simulator and isolation setup. Only start a [live search](src/search/README.md#start-a-billed-search) when you intend to spend API credits.

### Offline checks

```bash
uv run --locked --offline python -m pytest -q tests/test_search.py -k saved_search
uv run --locked --offline python -I -S guard/review.py
python3 -I -S rewind/check.py --tables --supplements
python3 -I -S joint/check.py --route --aperture --pace --grip
python3 -I -S discovery/check.py --replays
python3 -I -S lessons/check.py --replays
python3 -I -S intent/check.py --replays --signals --runtime --archives --conditions
python3 -I -S intent/sensitivity.py
python3 -I -S retention/check.py --replays
```

The first command reconstructs the saved StackCube and peg requests, programs and rankings. The second recomputes the two branch studies from the compact records. The third recounts the rewind experiment from the archived trajectories. The fourth checks the joint searches and later camera, timing and pickup experiments. The last five commands check the autonomous pilots, including the replay counts and the CPU comparison. None of these commands repeat the physics. The local `runs/` directory contains working files and is ignored by Git. The linked transcripts and study tables are tracked.


### How can we tell whether another task contributed?

Follow [one successful kit trial](pilots/discovery/index.html?task=kits&turn=5&v=1&i=2#feedback) to the six later requests that received it. The [prompt audit](../pilots/discovery/feedback.py) reconstructs which results arrived. The [structural comparison](../pilots/discovery/structure.py) checks for matching code in the response. A piece of code already present in the recipient's history cannot count as new borrowing.

The pilot never offered an import mechanism. For a new [library experiment](pilots/discovery/LIBRARY.md), follow the data through four files.

| Step | Where to inspect it |
|---|---|
| Choose the source | [`library.request`](../pilots/discovery/library.py) offers eligible functions from the complete peer program in this request only. DeepSeek may choose names in a `USE` comment or decline. |
| Build the candidate | [`_library.functions`](../pilots/discovery/_library.py) inspects definitions and dependencies in a bounded subprocess. `library.family` appends named definitions and reruns the usual admission checks. The reply remains unchanged in the request journal. |
| Verify actual calls | [`activation.attach`](../pilots/discovery/activation.py) detects shared definitions even in the control arm. A sandboxed copy reports entry into each definition on each step. The simulator follows the recorded commands and the observer must reproduce every one. |
| Compare the alternatives | [`contrast.evaluate`](../pilots/discovery/contrast.py) adds validation evidence after the last proposal. [`lab.choose`](../pilots/discovery/lab.py) uses the same ranking in both arms. A link or call confers no selection advantage. |

The [tests](../tests/test_discovery_library.py) include a two-task simulation with synthetic replies and a separate check on eight real pilot recordings. The synthetic reply controls the test fixture only. No human-authored controller is supplied to DeepSeek.
