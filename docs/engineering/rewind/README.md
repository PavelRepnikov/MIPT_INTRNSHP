# Can another movement rescue a stalled peg?

[Watch the robot](index.html?case=2/319086487&move=22#examples) · [See all 1,280 alternatives](index.html#branches) · [Compare two holds](index.html#contrast) · [Read the paper](rewind.pdf) · [Study plan](PLAN.md) · [Check the evidence](REPRODUCTION.md)

**Yes, on 16 of 40 simulated stalls.** We let ten existing robot programs reach the point where they were trying to push a peg forward and the wrist camera saw almost no progress. On each failed attempt we tried 32 different endings. The same movement, chosen automatically from the numerical search, recovered 10 stalls across five programs. It pulled the peg back while adjusting alignment, then pushed forward again. Both simple comparisons missed all 40.

**The chosen movement also helped on fresh layouts.** Ten other programs got one attempt per layout. With the new switch they inserted the peg **64 times in 640 starts**, up from **3**. Seven programs improved. Three still scored zero. The [one-attempt comparison](#how-we-tested-transfer) includes every start, even those where the robot never got close enough to switch.

**How much did pulling back matter?** A [second test](#did-the-backward-target-matter) kept everything else the same and removed just the backward target. That version still achieved **58 insertions** on the same 640 starts.

## Watch one attempt

The [original program](programs/02.py.txt) brought the peg to the opening. From commands 39 through 43, every command requested more than 10 mm of advance. The camera measured at most **3.77 mm** of tip travel. That was enough evidence to try a different movement.

| What happened next | Recording |
|---|---|
| The original kept trying until the 100-command limit. | [Original on scene 319086487](videos/p02-319086487-original.mp4) |
| The selected movement began at command 44 and succeeded at 60. | [Successful recovery](videos/p02-319086487-move22.mp4) |
| On another layout it stalled again. | [Selected movement on scene 334221528](videos/p02-334221528-move22.mp4) |
| A different setting succeeded there at command 85. | [Alternative movement 5](videos/p02-334221528-move05.mp4) |
| All 32 movements failed on an earlier program's first stall. | [Compare both attempts](index.html?case=1/129757379&move=22#examples) |

In the [first example](index.html?case=2/319086487&move=22#choice), the peg initially moves **away** from the goal. The gap rises from 97.4 mm to 137.3 mm after six commands. It gets smaller than the starting gap at the tenth command and reaches zero at the seventeenth. The camera estimates where the entrance is. The evaluator's private gap measures how far the tip still needs to travel to satisfy the insertion test deeper inside the hole.

![Three matched attempts show an initial retreat, one insertion by the chosen movement, an unsolved stall and one insertion by a different setting.](plots/traces.png)

## What the search discovered

We supplied a [family of movements](../../../engineering/rewind/motion.py) with adjustable timing, retreat, speed, alignment and camera use. DeepSeek had generated the starting programs in earlier searches. **No new model calls were made.** A seeded numerical search chose the settings using completed insertions. During each movement, the robot had access only to camera and joint observations and its own actions. Private distance measurements stayed with the evaluator.

The winning setting, **move 22**, aimed for a point 34.3 mm back for six commands while adjusting the peg's position and angle. Then it kept the gripper closed and aimed 24.9 mm farther forward at each command. These are targets. The physics determines how far the peg actually travels. The robot used one camera fit at the switch. [See the precise settings](results/movements.csv).

| Question on the same 40 development failures | Answer |
|---|---:|
| Would continuing straight help? | 0 / 40 |
| Would correcting alignment once and driving forward help? | 0 / 40 |
| What if we chose one of the 30 numerical draws uniformly? | 73 / 1,200 = 6.08% |
| How often did the single best numerical setting work? | 10 / 40 |
| How many stalls had at least one successful ending among all 32? | 16 / 40 |
| How many stalls defeated the entire menu? | 24 / 40 |

The 16 rescues came from six of the ten programs. Two stalls had only one successful move. The 1,280 alternatives share just 40 starting histories. Trying every ending tells us where this family contains a solution. The robot gets one choice on a new start.

| Number of wins | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [Stalls](results/cases.csv) with that many successful movements | 24 | 2 | 2 | 2 | 1 | 4 | 2 | 1 | 0 | 2 | 0 |
| [Movements](results/movements.csv) that solved that many stalls | 15 | 2 | 3 | 4 | 1 | 2 | 1 | 2 | 0 | 1 | 1 |

The first row counts 40 stalls. The second counts 32 movements, including the two references. No stall had more than nine successful movements. No movement solved more than ten stalls.

![All 40 stalls by 32 movement settings. The second plot shows how increasing the number of draws affects the best single setting and the number of stalls with any successful movement.](plots/grid.png)

## How we tested transfer

We fixed the movement in Git at `c5d8c91` before opening a fresh set of 64 layouts. Ten programs had supplied development failures. Another ten programs, drawn from different search groups, had been held back. Every program tried the same 64 new layouts. No start was selected for failure.

If the public warning fired, the evaluator tried the selected move, straight motion and simple recentering once each from the identical history. It kept the original result, including original successes. When the warning stayed silent, all four policies followed the same trajectory. This produces 640 paired starts in each group and 5,120 logical policy assignments.

| Programs on 64 fresh layouts | Warnings | Original wins | Straight | Recenter | Move 22 | Change from original, percentage points (95% interval) |
|---|---:|---:|---:|---:|---:|---:|
| Ten used for search | 281 | 8 | 8 | 11 | **83 / 640** | +11.72 (+8.75 to +14.84) |
| Ten held back | 234 | 3 | 3 | 5 | **64 / 640** | +9.53 (+6.88 to +12.66) |

On the held-back programs the rate rose from **0.47% to 10.00%**. The switch rescued 61 of 234 starts with a warning. On the search programs, it rescued 75 of 281. In both groups, all original wins happened **without** a warning. That explains why no win was lost here. The data do not show what would happen if the detector interrupted an otherwise successful insertion.

The [paired records](results/paired.csv) show where the extra wins came from. Compared with recentering, move 22 gained 59 and lost none on the held-back programs, a difference of +9.22 points (+6.72 to +12.03). On the search programs it gained 74 and lost two, a difference of +11.25 points (+8.28 to +14.38). Straight pushing always matched the original outcome.

![Paired changes on fresh layouts. The selected move improved seven programs in each group.](plots/transfer.png)

**The benefit varied.** Seven of ten [programs](results/controllers.csv) improved in each group. P15 and P16 accounted for 32 of the 61 additional held-back wins. P14, P17 and P21 gained none despite a combined 47 warnings. At least one program improved on 33 of the 64 layouts in the held-back group and 40 of 64 in the search group.

The 95% intervals resample the 64 shared layouts 10,000 times, holding the programs fixed. They omit uncertainty over which programs were generated and which settings were sampled. All programs came from a historical screen for recurring stalls. The results describe these controllers on one simulated peg task.

## Can the program do this without a rewind?

**Yes.** For every fresh start we ran the original code and the selected recovery together as a [single sandboxed program](../../../engineering/rewind/deploy.py). The program had the same initial camera image, then observed each new frame and remembered the actions it had issued. It received no recorded actions, future frames or branch labels.

The [1,280 fresh runs](forward.json) matched the assessment exactly, including all 147 insertions, the five errors and the starts on which no warning fired. We also [reran the 40 originals and all 1,280 development alternatives](direct.json) from reset. Across 2,600 checks and 253,823 commands, every action, state hash and outcome matched. Only timings were excluded from the comparison. The repeats verify the implementation on the same starts. They add no new trials to the success-rate estimate.

## Did the backward target matter?

Move 22 changed several things at once. We [specified a separate comparison](RETREAT.md) after seeing the development results and before reading the fresh outcomes. We kept the six commands of adjustment and the subsequent forward drive. We changed just the initial axial target from **−34.3 mm to 0 mm**. The simpler straight and recenter controls had skipped this adjustment phase altogether.

| Same starts, one target changed | Wins with 0 mm | Move 22 | Only move 22 won | Only 0 mm won | Difference in percentage points (95% interval) |
|---|---:|---:|---:|---:|---:|
| 40 development failures | 8 | 10 | 4 | 2 | +5.00 |
| 640 starts on search programs | 79 | 83 | 22 | 18 | +0.63 (−1.41 to +2.81) |
| 640 starts on held-back programs | 58 | 64 | 11 | 5 | +0.94 (−0.16 to +2.19) |

The target changed the actual motion. Across the 234 warnings on held-back programs, the tip moved backward a median of **37.7 mm** with move 22 and **0.7 mm** with the zero target. All 555 [paired interventions](retreat/paired.csv) ran for at least six more commands. [Overlay the two trajectories](index.html#retreat) on any development stall.

On the held-back programs the two versions shared 53 wins. The backward target helped on 11 starts and hurt on five. Both intervals include zero. The full routine improved on the original, but the experiment leaves the average benefit of this one target uncertain. The comparison reuses the 64 layouts. It does not isolate which of the remaining settings mattered most.

## What the diagnostic checks tell us

* **Early distance can mislead.** Six commands after switching, 57 of the 73 successful alternatives were farther from success than at the warning. That included all ten wins by move 22, with a median increase of 37.4 mm. Every failure of that setting initially moved away too. This [exploratory check](results/distance_checks.csv) used the selected movement's duration after selection.
* **Nine stalls would look impossible with an early cutoff.** [Move the progress deadline](index.html#patienceTest) to see how many solutions survive. Requiring a smaller gap at least once within six commands leaves only 7 of the 16 recoverable stalls. All 16 have a surviving option by command 13. All 73 successful endings survive by command 14. These [retrospective counts](results/patience.csv) use private measurements from completed trials.
* **The choice depends on the source programs.** We omitted one development program at a time and chose on the other nine. Eight folds picked movement 22 and two picked movement 17. Together the ten choices rescued [8 of 40 omitted stalls](results/leave_one_out.csv). These are the same development histories.
* **More attempts reveal different things.** Over all uniform subsets of ten numerical settings, the average best single setting solves 8.11 cases, and at least one setting solves 12.43 cases on average. With all 30, those numbers are 10 and 16. The [budget table](results/opportunities.csv) averages subsets of the observed menu. It does not predict the value of unexplored movements.

## Two programs, one layout

Open the [synchronized replays](index.html#contrast) and select **+12 commands**. Both robots applied exactly the same recovery settings. Both brought the tip inside the opening. The simulator shows P14's camera housing pressing against the fixture. Three commands later P15 finishes. P14 still has 44 commands left at that point and times out.

| Scene 2124171405 | [Program P14](contacts/p14.mp4) | [Program P15](contacts/p15.mp4) |
|---|---:|---:|
| Warning after command | 41 | 73 |
| Tip ahead of tool at the warning, measured along the opening axis | 88.3 mm | 129.3 mm |
| Distance to native success at the warning | 73.0 mm | 70.5 mm |
| Camera force on fixture at +12 commands | 35.25 N | 0.00 N |
| Camera force on fixture at +15 commands | 34.91 N | 116.41 N |
| Final result | Timeout at 100 | Insertion at 88 |

We chose these programs **after** seeing the results. They triggered on 12 of the same layouts. Move 22 worked on 11 for P15 and none for P14. The example is the first of those layouts in the registered order with different outcomes.

The public camera estimate and the tool center give the tip projection before switching. The [contact forces](CONTACTS.md) come from the simulator after scoring. The program has no access to them. P14 kept pressing for the rest of the attempt. P15 registered **116.41 N on the winning command**. The success test looks at the peg tip and ends the attempt at insertion. A successful attempt can still involve a large force. No measurement here establishes safe physical operation.

We [measured all 555 switches](contacts/trials.csv) to move 22. We sampled the simulated force at the end of each command, so brief contacts can be missed. For the housing against the fixture, we counted any sample above 1 N after the switch. We counted contact as sustained if the final five samples all exceeded 1 N.

| Programs and outcome after switching | Switches | Any housing contact | Sustained contact | Median tip ahead of tool at the warning |
|---|---:|---:|---:|---:|
| Search, timeout on fresh layouts | 206 | 100 | 100 | 125.9 mm |
| Search, insertion on fresh layouts | 75 | 24 | 0 | 146.2 mm |
| Held back, timeout | 173 | 113 | 111 | 124.6 mm |
| Held back, insertion | 61 | 11 | 0 | 145.7 mm |

In 10 of the 11 held-back wins with contact, the first reading above 1 N came on the winning command. A timeout gives the robot more time to keep pushing. The 111 sustained contacts among held-back failures can be a consequence of the stall. In only 12 of P14's 21 failures did the housing meet this criterion. The [full breakdown](contacts/index.json) includes the 40 development cases, peg contacts and alternative thresholds.

The robot can estimate tip projection **before** choosing its next action. That makes it worth testing as a clue to whether there is room for the wrist. The programs also vary in how they approach. A controlled change to the earlier grasp on new layouts would be needed to test its contribution.

![One matched layout with the insertion gap and contact force on both clocks, followed by recovery outcomes on fresh layouts.](plots/fixture.png)

## Could the robot choose by how far the peg sticks out?

We checked this [after seeing the outcomes](../../../engineering/rewind/projection.py). We paired each successful switch with every unsuccessful switch in the same group. Then we asked how often the tip projected farther ahead of the tool in the successful attempt, using **only the camera estimate at the warning**.

| On fresh layouts | All pairs | Only pairs from the same program |
|---|---:|---:|
| Search programs | 11,777 / 15,450 (76.2%) | 617 / 1,260 (49.0%) |
| Held-back programs | 8,550 / 10,553 (81.0%) | 582 / 900 (64.7%) |

The comparison weakens when the program stays fixed. Each attempt appears in many pairs. A program with no successful switch contributes no pairs to the last column. These percentages describe how often a single measurement ranks the two attempts correctly. They are **not insertion rates**.

Choosing a movement is harder still. The two backward targets gave different outcomes on just 16 held-back starts. Only P16 had both a gain and a loss, giving six pairs within one program. That leaves too little evidence for choosing a target from this measurement alone. We fitted no threshold and made no policy changes.

## How to follow the evidence

1. [Design](../../../engineering/rewind/design.py) draws distinct programs and layouts from a frozen schedule. [Registration](registration.json) records the inputs and machine. The [screen](results/screen.csv) took 111 layouts to find four qualifying timeouts per program. The reserve was unused.
2. [Replay](../../../engineering/rewind/engine.py) starts at reset. Every physical state and action through the warning must match the original. Each alternative keeps the remaining clock. All 40 unchanged controls repeated the original timeout. All 1,280 alternative action streams differed from their respective originals on the next command.
3. [Selection](../../../engineering/rewind/scoring.py) uses native success, the number of programs helped, speed on wins and finally movement index. Compare the [40 cases](results/cases.csv), [32 settings](results/movements.csv) and [selection record](selection.json).
4. [Compilation](../../../engineering/rewind/deploy.py) attaches the chosen movement and live camera observer to a generated program. The [verification plan](FORWARD.md) checks its decisions in a single uninterrupted sandbox session. The [reproduction guide](REPRODUCTION.md) includes a two-scene example.

## What ran

The [three registered stages](results/summary.json) used 4,256 simulator executions, 419,328 commands and 63.1 minutes of active collection. The 5,120 logical assessment assignments required 2,825 executions. The 515 warnings led to 1,545 additional trajectories. Every intervention first changed the command immediately after the warning.

Five original attempts by [P13](programs/13.py.txt) raised a controller error after command 48. The public observer had no opening axis and never warned. These five starts count as failures under all four methods. All other registered executions ended in a native success or a 100-command timeout.

One reset in the search required the predeclared RGB rounding allowance. No trial was interrupted. After the last assessment execution had been saved, the collector stopped before writing the final [assessment record](assessment.json). Resuming the same collector added 7.1 seconds to its clock. All 2,825 execution files and 64 reset frames were byte-identical across the resume.

Two later diagnostic processes stopped before publishing their measurements. Their logs showed at least 375 zero-shift trials and 200 contact replays. We added [per-episode saves](../../../engineering/rewind/checkpoint.py) and repeated both checks on the same recorded inputs. The published counts and timings use the complete runs. The interrupted work added no independent evidence.

## What remains open

The practical next question is whether a controller can recognize which of several successful movements fits the current stall. The [warning windows](results/warnings.json) contain the public measurements through the decision. Pair them with the [branch outcomes](results/search.csv) using program and scene as join keys. Keep those identifiers, private diagnostics and the fresh assessment out of policy inputs. A future study would need new layouts and a comparison with the frozen single choice.
