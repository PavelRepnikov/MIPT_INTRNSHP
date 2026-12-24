# When an insertion reaches the opening and stops

[Paired replay](../index.html?film=full-only#replay) · [Study results](../RESULTS.md) · [Diagnostic design](PLAN.md) · [Entrances](../../../../engineering/wrist/progress/results/entrances.csv) · [Warnings](../../../../engineering/wrist/progress/results/intervals.csv) · [Summary](../../../../engineering/wrist/progress/results/summary.json)

**Exploratory analysis.** We saw the pilot outcomes, the new-layout transfer scores and the closest approaches before designing this check. We fixed the warning criteria before extracting them from the deployment records. The observer never controlled a robot, revised a program or chose a winner. No model received a warning.

**The tip often stopped while the tool kept moving.** On the [separate validation check](#what-changes-if-the-camera-tracks-movement-directly), tracking the tip when all six images were usable increased coverage from 43.83% to 68.79% and precision from 88.54% to 92.56%.

## How far did the tip advance after reaching the entrance?

The [evaluator](../../../../src/evaluator/simulator.py) marks entry when the leading point reaches the front plane of the socket within the allowed transverse bounds. The native goal requires the point to travel further. From the first entry frame, measure the largest positive change of its X coordinate in the opening frame, including zero. The first three numeric columns below after the count are medians. All 48 assessment successes and 1,265 failures reached this milestone. The remaining 3,997 executed failures never did. The 90 empty positions have no trajectory.

| Assessment episodes | Count | Commands left at entry | Axial shortfall at entry | Maximum further advance | Advanced ≤5 mm |
|---|---:|---:|---:|---:|---:|
| Failed after entry | 1,265 | 21 | 85.04 mm | 1.43 mm | 768 |
| Same failures with ≥10 commands left | 875 | 31 | 86.13 mm | 0.96 mm | 621 |
| Succeeded | 48 | 23 | 77.38 mm | 81.81 mm | 0 |

Commands left means 100 minus the command number that first reached the entrance. A success ends the run early. Successful episodes used a median of ten further commands. A failure at the entrance can reflect a misaligned grip, an obstruction, a stationary command, a release or insufficient time. A tip coordinate alone does not distinguish those causes.

### Two examples with opposite outcomes

| Selected program on a diagnostic start | First entry with / without tracker | Further advance with / without | Result |
|---|---|---|---|
| [W 17, start 1587593621](../index.html?film=full-only#replay) | 78 / 78 | 71.23 / 1.71 mm | Only the [original](../videos/06d3bed708f17b31-1587593621.mp4) succeeded, at command 89. The [masked version](../videos/388f44531dce4097-1587593621.mp4) timed out. |
| [W 33, start 961952725](../index.html?film=hidden-only#replay) | 45 / 39 | 0.11 / 77.87 mm | The [original](../videos/090923de4215bda4-961952725.mp4) timed out. The [masked version](../videos/2f6f0f14a1296f06-961952725.mp4) succeeded at command 67. |

These are [predefined examples](../EXAMPLES.md) on the separate 32-start panel. Their positions come from [verified command replays](../geometry/PLAN.md). They illustrate why a successful arrival can coexist with a failed insertion. They do not appear in the table of assessment entrances.

## Could a coding agent receive a useful warning?

We replayed all 78 distinct previously selected programs' recorded actions on the [128 transfer starts](../deployment/PLAN.md). There were 9,984 episodes. We verified each reset, command, state and milestone against the original. Each source and start has equal weight here. This differs from the deployment study, which weights outcomes by the probability of choosing a program.

The [public calculation](../../../../engineering/wrist/advance_signal.py) uses the calibrated opening at reset and the current arm and gripper measurements. After verifying pickup and transport, it estimates the peg tip from the wrist image. If that fit is unavailable, the observer uses the measured pickup grip and current forward kinematics. Both estimates require a verified hold. A missing opening or missing hold produces no warning.

A warning requires all three observations over five completed commands, a quarter of a second.

1. The tip starts near the mouth, between 10 mm outside and 20 mm inside the front plane. Both transverse coordinates must lie within the estimated opening radius plus 10 mm.
2. At least three of the commands request 10 mm or more of forward translation each. This uses the first three normalized action channels projected onto the observed inward axis.
3. The tool center advances at most 5 mm from its starting coordinate throughout the interval. We use maximum excursion so retreating after an advance cannot conceal the advance.

The [private comparison](../../../../engineering/wrist/advance_scores.py) independently evaluates the same vicinity and commands in the true socket frame and measures the tip's actual travel. This event describes limited motion under an attempted advance. It cannot certify contact or rule out a later success.

There were **3,615 episodes with a physical event** across 65 of 78 programs. Among 144 eventual successes, six had this kind of interval earlier in the trajectory.

| Public observation | Flagged episodes | First matches | Precision | Coverage | Any match | Warned and succeeded |
|---|---:|---:|---:|---:|---:|---:|
| Wrist fit with rigid fallback | 1,759 | 1,581 | 89.88% | 43.73% | 1,621 | 4 |
| Rigid pickup grip only | 1,575 | 1,235 | 78.41% | 34.16% | 1,311 | 4 |
| Wrist with fallback, skip travel check | 3,905 | 1,919 | 49.14% | 53.08% | 2,917 | 116 |

**Precision** divides the number of first warnings matching a physical event on the exact same interval by all episodes with a warning. **Coverage** uses the number of episodes containing a physical event as its denominator. A correct warning later in the episode counts only in the any-match column if the first warning was incorrect. We count each episode once. There is no assumption of independence across overlapping windows, shared sources or layouts.

### When did a warning mislead?

Among the 1,759 first warnings from the wrist observer, the true tip was outside the vicinity in 155 and moved more than 5 mm in another 23. No other first warning failed the command test. The median absolute difference between maximum tool and tip advance at the first public opportunity was 4.39 mm. This comparison uses the 3,905 episodes meeting the public vicinity and command conditions **before** checking tool travel. Restricting it to the 1,759 warnings lowers the discrepancy to 1.42 mm.

**The source of the estimate matters.** Among first warnings with a current wrist fit, 1,427 of 1,486 matched (96.03%). When the wrist fit failed and the observer used the rigid fallback, 154 of 273 matched (56.41%). The fallback supplied 116 of the 155 vicinity errors. These subsets have different visibility conditions. The difference is descriptive. It cannot establish the effect of replacing one estimate with the other on the same interval.

The observer warned on 57 programs. The five with the most warnings supplied 428 (24.3%). The largest count was 92 for the [shared founder in repetition 10](../index.html?rep=10&arm=wrist&slot=2#proposal). Of the 1,581 correct first warnings, 1,290 occurred with at least ten further commands in the record. The median was 28 further commands. Three correctly warned episodes and one incorrectly warned episode still succeeded. A warning cannot by itself justify abandoning a trial.

### What did the tool measurement miss?

We examined the missed events after checking the initial results. For every episode with a physical event, consider all intervals when it was present. Count each episode at the furthest point reached by the public observer on any one of these intervals. In 225 there was no opening estimate. In another 401 there was no usable held-tip estimate. In 72 the observer estimated the tip outside the vicinity. No further episode failed solely on the command projection.

In **1,296 episodes**, the public observer recognized a nearby peg and repeated forward requests on at least one physical event window. It missed every event because the tool advanced more than 5 mm when the real peg tip did not. The remaining 1,621 episodes had at least one match, including 40 whose first flag was incorrect. The [comparison code](../../../../engineering/wrist/trajectory.py) separately recomputes the original public and physical masks from the saved frames and actions.

Tool motion was particularly misleading for the selected W program in [repetition 18](../index.html?rep=18&arm=wrist&slot=7#proposal). The true tip showed limited movement under forward commands on 81 of 128 starts. The tool measurement missed all 81 for this reason. We cannot identify the cause of the discrepancy from a comparison of forward excursions alone.

## How often could an edit receive this information?

A selected program's behavior may differ from the behavior of its earlier revisions. We therefore [specified a separate check](../opportunity/PLAN.md) before applying the observer to either panel. We examined **all 153 requests** restricted to placement, including two retries. The 78 B requests used 31 reference programs within searches. The 75 W requests used 35. Each reference was evaluated on eight search layouts. A repeated edit can receive the same evidence.

We replayed 51,380 commands from all 528 search records. Only the public measurements, the program's phase labels and commands can enter the proposed text. The first placement command occurs in 502 records. In 220 of them, the generated program resumed an earlier phase of the control cycle. We retained three counts to distinguish a warning anywhere, a window beginning at or after the first placement command, and a window made up of five placement commands. Only the last qualifies for a placement message. A recurrent warning requires two or more of the eight starts within a single panel.

| Placement panels | B with a warning | W with a warning | B with recurrent warnings | W with recurrent warnings |
|---|---:|---:|---:|---:|
| First request in a search | 13 / 17 | 13 / 17 | 11 / 17 | 11 / 17 |
| Distinct reference programs within searches | 24 / 31 | 28 / 35 | 18 / 31 | 24 / 35 |
| Requests, including repeated references | 62 / 78 | 61 / 75 | 50 / 78 | 55 / 75 |

The first requests shared their parent histories. Restricting the window to placement left all counts unchanged. **Only 13 of the original 40 groups could see a warning**, since 23 had no placement edit and four had no such windows. Of the 13 first requests, 12 had at least one warning starting from a current wrist fit. The other depended entirely on the fallback.

Of the 528 original records, 158 had a placement warning starting with a wrist fit and 24 with the fallback. There were 26 without a placement command, 68 with no five-command placement run, 60 without a usable tip, 76 without a qualifying attempt and 116 with an attempt but no warning. A lack of evidence cannot establish forward progress.

For example, the [first W edit in repetition 17](../index.html?rep=17&arm=wrist&slot=6#search) would have received warnings on four starts. On those intervals the tool advanced at most 1.8, 3.0, 4.4 and 3.1 mm respectively. Those measurements would have been available after commands 85, 84, 84 and 84. The other four starts had either no qualifying attempt or no placement command. The first edit in [repetition 18](../index.html?rep=18&arm=wrist&slot=7#proposal) had one such warning, at command 94.

The proposed paragraph fit all 123 requests with a warning. The longest addition took 729 serialized bytes. The largest resulting request used 32,056 of the available 65,536 bytes.

The [eight readings per reference](../../../../engineering/wrist/opportunity/results/windows.csv) retain each missing reason. The [archived request analysis](../../../../engineering/wrist/opportunity/results/requests.csv) shows only the **proposed** additional text. We inserted it into temporary copies to measure size. A panel with no qualifying warning adds no text. No model received the new observations. Availability on search starts cannot establish accuracy there, and a readable message cannot tell us which code a model would generate.

## What changes if the camera tracks movement directly?

After diagnosing these errors, we [fixed one change](../trajectory/PLAN.md). Where all six frames have a wrist fit, measure the largest forward excursion of the fitted tip itself. If any fit is missing, use the tool for the entire interval. This keeps the starting position, vicinity check, commands and thresholds fixed. It also avoids measuring a jump between two different estimators.

The 128 deployment layouts motivated this change. We checked it separately on the 20 original validation layouts, using all 2,020 distinct combinations of program and start. They cover 101 programs and 4,720 recorded validation executions, including both checkpoint leaders. We knew the outcomes and had not yet extracted the new measurements. This is an exploratory check on earlier data. We replayed the recorded actions without re-executing the programs or changing selection.

**Using the fitted tip raised both precision and coverage on both panels.** None of the physical labels changed. In this table, “tip when visible” means that the entire six-frame interval must have a wrist fit. Otherwise both observers use tool travel. Each source and layout counts once.

| Recordings | Travel measurement | Warnings | First matches | Precision | Coverage | Any match | Warned and succeeded |
|---|---|---:|---:|---:|---:|---:|---:|
| [Deployment](../../../../engineering/wrist/trajectory/results/deployment.csv) | Tool | 1,759 | 1,581 | 89.88% | 43.73% | 1,621 | 4 |
| 9,984 episodes, 3,615 with a physical event | Tip when visible | 2,656 | 2,481 | 93.41% | 68.63% | 2,519 | 4 |
| [Validation](../../../../engineering/wrist/trajectory/results/validation.csv) | Tool | 349 | 309 | 88.54% | 43.83% | 315 | 0 |
| 2,020 episodes, 705 with a physical event | Tip when visible | 524 | 485 | 92.56% | 68.79% | 489 | 0 |

On deployment, **909 episodes gained a correct first warning and nine lost one**. Of the gains, 894 came from the 1,296 episodes missed because of tool travel. In the other 15, the previous observer matched only at a later opportunity. Of 78 programs, 38 had more correct first warnings, 38 had the same count and two had fewer. On validation, 176 episodes gained a match and none lost one. Thirty of the 101 programs gained correct first warnings and 71 tied. The [comparison](../../../../engineering/wrist/trajectory/results/summary.json) covers all 993,792 deployment commands and 200,544 validation commands.

For example, the selected W program in [repetition 18](../index.html?rep=18&arm=wrist&slot=7#proposal) had 81 deployment episodes with limited peg travel. Using tool motion gave zero matches. Tracking the tip recovered 77 with no incorrect first warnings. On validation this program went from zero to 15 matches out of 15 physical events.

### What happens if a fit is missing?

| Source of first travel measurement | Deployment matches / warnings | Precision | Validation matches / warnings | Precision |
|---|---:|---:|---:|---:|
| Wrist fits in every frame | 2,266 / 2,309 | 98.14% | 440 / 447 | 98.43% |
| Tool travel after a missing fit | 215 / 347 | 61.96% | 45 / 77 | 58.44% |

These rows use the updated observer and different subsets of intervals. A tool-based warning is a weaker reason to infer how the peg moved. The distinction is observable during search. The true positions used to judge agreement must remain with the evaluator.

## What could the next coding agent learn?

The [new calculation](../../../../engineering/wrist/trajectory/results/requests.csv) would reach 15 of 17 first placement edits, or **15 of all 40 groups**. It gained a single warning in each of [repetition 7](../index.html?rep=7&arm=wrist&slot=8#proposal) and [repetition 22](../index.html?rep=22&arm=wrist&slot=6#proposal). Twelve of the 17 first edits would receive warnings on at least two starts. The 23 groups with no placement revision remain out of reach.

Across all 153 requests, 73 of 78 in B and 70 of 75 in W could receive a note. Twenty gained that opportunity and none lost it. Of 528 [search recordings](../../../../engineering/wrist/trajectory/placements.csv) used as references, 189 had a warning using continuous tip measurements. Four used tool travel despite an initial wrist fit, and 24 used tool travel with an initial grip estimate. The rest had no qualifying interval.

After seeing these results, we wrote a [second prototype](../../../../engineering/wrist/tip_note.py). It names the source, elapsed commands and maximum advance, explicitly distinguishing a tool estimate from a measured tip. It keeps missing observations separate and adds nothing if all eight trials lack a warning. We checked all 143 informative notes in copies of the corresponding requests. The maximum addition was 790 bytes and the largest proposed request used 32,105 of 65,536 bytes.

To compare the proposals, open the [first placement edit in repetition 18](../index.html?rep=18&arm=wrist&slot=7#proposal) and expand **Could this edit receive a movement warning?** The tool estimate flags one start, while tracking the tip whenever possible flags three. The model actually saw only the separate entry measurements shown under **Extra text in the request**.

A future experiment could compare the same placement requests with and without the proposed note, retaining all ten proposal slots and the same public observations. Judge it on independent discoveries and unseen native successes. Detecting limited motion cannot tell the model why the peg stopped, whether a given correction will help or whether it should retry. Neither proposed warning has been tested on new model draws.

The [reproduction guide](../REPRODUCTION.md) covers the stored positions, raw deployment records, measurement evidence and independent replays. The [boundary tests](../../../../tests/test_wrist_advance.py) include a transient advance followed by retreat, a missing camera estimate, an incorrect opening direction, a late correct flag and a success after a warning.
