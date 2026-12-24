# Can the search learn when to change the pickup?

This experiment follows the [push timing test](../pace/README.md). We have seen its results. We will make a new choice and compare it with the unchanged timing winner on **2,048 new layouts**. This is one numerical search with no new model requests.

## Motivation and scope

The timing controller can recover an alignment error in the last 19 commands. It still assumes a single way of picking up the peg is adequate across layouts. Two possible exceptions suggested by the earlier study are a heavy peg rotating between the fingers and a grasp point near the limit of the arm's reach.

On the previous 192 validation layouts, five of eight failures had estimated peg volumes above 550 cm³. On the previous test, 19 lifted pegs had no accepted wrist fit before command 74 and failed to enter. Their tips were well below the opening before the push. In all nine cases without a grasp, the nominal pickup was at least 790 mm from the arm base in the table plane. These patterns motivated the two features and the direction of their tests. We will learn the actual cutoffs and motions from fresh data. The timing test is now development evidence for this experiment.

**Primary question.** Does the procedure below select a controller with more native insertions than the timing winner? A secondary question is whether choosing among grips from the camera improves over using one fixed grip from the same library. We will report negative or tied results and keep the validation choice even if a different program wins the test.

## What can change

Start from the exact program selected by the timing study. Keep the 100-command horizon, cameras, sandbox, opening repair, transport code, wrist updates, timing and fallback. The [compiler](../../../../engineering/joint/grip/controller.py) can change four quantities during pickup only. A change to the grasp can of course change every subsequent image and action.

| Setting | Range | Original |
|---|---:|---:|
| Distance behind the measured center | 18–70 mm, capped at 80% of half length | 58 mm |
| Pinch height relative to the center | −4.5 to +4.0 mm in 0.1 mm steps | +0.8 mm |
| Height added to the pinch point on lift | 70–120 mm | 100 mm |
| Commands before requesting the full lift | 1–10, linear ramp | 1 |

All inputs come from the original calibrated cameras, robot model and joints. The pickup rule uses the initial peg measurement. It estimates volume as the product of the three full dimensions rounded to the nearest cm³. This is a proxy for load assuming common material. It estimates reach as the horizontal distance in millimeters from the known base at (−615, 0) mm to the nominal 58 mm grip, rounded to the nearest millimeter. A missing peg measurement keeps the parent's existing handling. No private diagnostic signal is passed to the search or controller.

## Design

The registration binds the code, seeds, earlier results and stage order before collection. [The panel generator](../../../../engineering/joint/grip/design.py) excludes earlier registered layouts, the [48 layouts from a reproduction run](../../../../engineering/joint/grip/rehearsal.json), and example seeds 20 and 37. The ledger checks physical layout fingerprints across panels and reuses the same saved reset image and physical state within each layout. All split sizes, candidate counts and preferences below are fixed.

1. **Find failures.** Run the parent on 1,024 new starts. Take the first 40 native misses in panel order, or all if fewer. Match each to the unused parent success minimizing squared volume difference plus four times squared reach difference, with ties in panel order. Stop when either pool runs out. Exclude faults from the matched sample but count them as failures in every reported score. The matched sample is deliberately difficult.
2. **Search on the pairs.** Reuse the recorded parent attempts and run 39 distinct edits on the matched starts. The [search](../../../../engineering/joint/grip/search.py) cycles among changing only grip distance, changing only the other three fields and drawing all four. This makes 18 independent draws. For 21 mutations, cycle among overall performance and performance on the upper quartile of the matched sample by volume or reach. The first mutation uses volume. Pick among the top four with weights 4, 3, 2 and 1. Change one or two fields with equal probability. Each change samples a different integer from either its whole range or a neighborhood with radius one sixth of the range rounded down, at least one, clipped at both ends. Reject repeated settings.
3. **Retain different solutions.** Rank by wins, then fewer faults, fewer total commands on wins and earlier slot. For a specialist, rank first by wins and then fewer faults within the focus group, then by the overall ranking. Keep the parent and six edits. Take the two best overall, then the best remaining edit for each upper quartile, volume first. Twice more, take the best remaining edit on the layouts that none of the retained programs solved, recomputing that set after each choice. Use overall ranking if every layout is covered.
4. **Fit decisions on a separate panel.** Execute all seven on the same 768 new layouts. Use this same outcome matrix to select one fixed program, including the parent, and fit rules with one and two threshold tests. A rule checks whether volume or reach exceeds a cutoff. Enumerate volume cutoffs in multiples of 10 cm³ and reach cutoffs in multiples of 5 mm. The two-test rule uses each feature once and tries both orders. The first matching condition selects one of the six edits. Otherwise retain the parent. Allow the same edit in both branches. Require at least four calibration starts per branch, including the default. Maximize native completions, then minimize faults and the number of changed pickups. Break ties lexicographically on the ordered triples of feature index (volume first), cutoff and original search slot.
5. **Choose on validation.** Run the parent, best fixed program, one-test rule and two-test rule on **512 additional starts**. Choose by wins, then fewer faults, then the order just listed. Commit the full selection before starting the test. The parent stays available even if all edits fail.
6. **Test once.** Evaluate those same four programs and the earlier strong controller from before joint tuning on all **2,048 untouched starts**. For each conditional rule, also run the selected branch by itself on every test layout. Record exact matches of resets, actions, physical states, milestones and outcomes. Include discrepancies in the results. The validation choice remains fixed. No test score, trace or diagnostic enters training.

## Accounting and analysis

The maximum training cost is 1,024 + 39 × 80 + 7 × 768 + 4 × 512 = **11,568 assignments**. The parent scores in the balanced screen come from the initial 1,024 and use no additional assignments. Training layout counts differ from the positions shown in screening plots. Testing uses 7 × 2,048 = **14,336 assignments**, including the two branch checks. Every identical controller and layout pair within a stage runs once. Record distinct executions, commands, interrupted trials, faults, and active collection time. A simulator or infrastructure interruption can resume an unfinished trial. A completed outcome always stands.

Report the paired gain and loss counts, the percentage point difference and a percentile interval from 10,000 paired bootstrap resamples of layouts using the [existing analysis](../../../../engineering/joint/stats.py). The primary contrast is the validation choice against the parent. Additional comparisons include the prior controller, the fixed choice, both rules and performance by selected branch. Secondary intervals are exploratory and unadjusted. Show representative gains, losses and shared misses when available. The measurements describe fixed programs on simulated peg insertion. A single search cannot estimate how much its results vary across optimizer seeds.
