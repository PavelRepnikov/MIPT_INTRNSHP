# When should the robot change its pickup?

[Search plan](PLAN.md) · [One-setting comparisons](ablation/PLAN.md) · [Reproduction guide](REPRODUCTION.md) · [Previous timing experiment](../pace/README.md)

## What the camera decides

The robot has 100 commands to pick up a peg, turn it and push it through a square opening in ManiSkill 3. One of the hardest failures begins **before the push**. A long peg can turn in the fingers during transport. The robot may reach the opening with the tip pointing down. Waiting near the opening helps only if the robot can still measure where the peg is.

On the [previous 1,024 layouts](../pace/README.md), 19 failures stood out. The robot had lifted the peg and found the opening, yet could no longer fit the peg in the wrist view. The simulator still detected a grasp in all 19 at each of five checkpoints. Median downward tilt in the hand grew from 6.9° after lift to 16.9° before the usual wrist update. The tip ended up a median 53.2 mm below the opening before the push. In nine other failures the grasp never took. All nine required a long reach.

That earlier test informed this experiment. We supplied two measurements the robot can get from its initial camera image. Estimated volume is a proxy for weight under a common material assumption. Reach is the horizontal distance from the base to the usual grasp point. **The search learned the cutoffs, pickup settings and which rule to use.** It chose the same alternative for both conditions.

| First matching condition | Slot | Grip behind center | Lift above grip |
|---|---:|---:|---:|
| Estimated volume above 460 cm³ | 19 | 45 mm | 92 mm |
| Otherwise, nominal reach above 790 mm | 19 | 45 mm | 92 mm |
| Otherwise | 0 | 58 mm | 100 mm |

The program rounds both measurements to integers before the strict comparisons. The same grip handles a peg that satisfies both conditions. We count such a layout once under volume. Both pickups pinch 0.8 mm above the measured center and request the full lift in one command. Transport, camera updates, the timing rule and fallback are unchanged. A change to pickup can still change every later observation and motion.

## How the robot learned the rule

1. **Find useful examples.** The timing controller solved 976 of 1,024 new starts. The search paired the first 40 failures with 40 similar successes. This deliberately difficult sample exposes both repairs and regressions.
2. **Generate pickups.** The [numerical search](../../../joint/grip/search.py) tried 18 draws and 21 mutations. Slot 10 moved the grip to 44 mm and won 59 of 80. Its descendant, slot 19, moved to 45 mm and shortened the lift from 100 to 92 mm. It recovered 22 misses and lost one success for a total of 61. Several edits tied. The [compiler](../../../joint/grip/controller.py) embeds the chosen settings in the earlier program descended from a DeepSeek proposal. This stage made no model requests.
3. **Test where a pickup works.** The search kept six edits and the original. It ran all seven on the same 768 calibration layouts. It chose the best fixed pickup and fit both a one-condition and a two-condition rule. The search could choose different edits for different conditions.
4. **Select once.** We compared the four options on 512 new validation layouts. The two-condition rule won 497, gaining 10 and losing two against the timing controller. The [choice](../../../joint/grip/selection.json) was committed at `df921f2` before the 2,048-layout test.

### Why use the new grip only sometimes?

Using slot 19 everywhere actually lost 12 insertions on balance during calibration. The camera rule used it only where it had helped. The table comes from the same data used to choose the thresholds, so it explains the decision. Generalization has to be judged on separate layouts.

| Calibration layouts grouped by first match | Starts | Original wins | Always slot 19 | Two-condition rule |
|---|---:|---:|---:|---:|
| Large peg | 126 | 107 | 119 | 119 |
| Long reach only | 6 | 3 | 5 | 5 |
| Neither | 636 | 621 | 595 | 621 |
| **Total** | **768** | **731** | **719** | **745** |

Only six calibration layouts triggered the reach condition alone. On validation, adding reach to volume contributed one net win. The best **fixed** candidate was the original controller. Slot 18 tied its 731 wins but used 14 more commands across successes. Fixed and original therefore have exactly the same code and share runs.

The [registration](../../../joint/grip/registration.json) fixes the panels and optimizer. We registered [four pickup comparisons](ablation/PLAN.md) during training after seeing some early screen results and before validating or testing any choice. These comparisons can explain the two-condition program even if its performance on the test is disappointing.
