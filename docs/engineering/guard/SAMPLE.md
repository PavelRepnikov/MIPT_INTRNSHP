# Which programs entered the paired comparison?

We ran the [registered screen](PLAN.md#challenges-and-eligibility) on all 123 [historical candidates](CENSUS.md). Each reproduced its nominated insertion. **Fourteen** also raised a qualifying exception when the default opening estimate was absent. All 14 entered the comparison. The cap was 24. We committed [the sample, paired order and request hashes](../../../engineering/guard/pairs.json) in `151574e` before requesting any new model completions.

## Reset and challenge mixture

| Reset group | Default only | Both | Square only | Neither | Total |
|---|---:|---:|---:|---:|---:|
| Distinct historical winning layouts | 38 | 11 | 2 | 1 | 52 |
| Same starts counted per nominated program | 96 | 23 | 3 | 1 | 123 |
| Unfiltered fresh survey | 190 | 35 | 16 | 15 | 256 |
| Seven-start challenge, each of four groups | 1 | 1 | 3 | 2 | 7 |

The [reset record](../../../engineering/guard/panels.json) preserves the public observations' availability flags and physical fingerprints. A square fit can be available when the default estimate is absent. Only the default estimate routes the program.

The missing-target fraction was 31/256 (12.1%) on the fresh survey and 5/7 (71.4%) on each designed challenge before adding the nominated win. We used the fresh layouts in survey order within these four groups. Assignment to one of the four challenge panels and the order of the eight starts were randomized as specified. The 14 admitted programs saw 38 distinct layouts across their 112 diagnostic positions. The separate assessment contains 680 new, unfiltered layouts shared by all programs.

## Admission in frozen order

A family is the prior study and search seed, or the original draft number for the earlier failure experiment. A line identifies the expression that raised an exception in the original source. The last column gives the number of such exceptions out of eight. Each row has only one observed exception class and line pair.

| Program | Family | Challenge group | Diagnostic wins | Wins without default | Failing expression | Line | Faults |
|---:|---|---:|---:|---:|---|---:|---:|
| 122 | allocation/706304798 | 3 | 1 | 0 | `mem['target']` | 146 | 1 |
| 117 | allocation/706304798 | 2 | 1 | 0 | `mem['target']` | 146 | 1 |
| 72 | main/202717 | 4 | 2 | 0 | `target[:3, :3]` | 113 | 2 |
| 31 | main/202730 | 1 | 1 | 0 | `target[:3, 0]` | 165 | 5 |
| 21 | main/202704 | 3 | 1 | 0 | `target[:3, :3]` | 118 | 5 |
| 68 | allocation/546583364 | 2 | 1 | 0 | `mem['target']` | 128 | 2 |
| 22 | wrist/1328193663 | 3 | 1 | 0 | `mem['tool_des']` | 126 | 1 |
| 90 | recovery/201 | 4 | 1 | 0 | `mem['grasp_pos']` | 53 | 2 |
| 76 | recovery/201 | 3 | 1 | 0 | `mem['grasp_pos']` | 50 | 2 |
| 93 | recovery/201 | 4 | 1 | 0 | `mem['grasp_pos']` | 54 | 2 |
| 50 | recovery/56 | 1 | 1 | 1 | `tgt[:3, 3]` | 101 | 2 |
| 114 | recovery/201 | 1 | 1 | 0 | `mem['grasp_pos']` | 72 | 2 |
| 54 | main/202717 | 3 | 1 | 0 | `target[:3, :3]` | 113 | 2 |
| 74 | main/202717 | 2 | 4 | 2 | `target[:3, :3]` | 113 | 2 |

Seven of the 14 programs came from just two families. Of their 18 original insertions, 15 were on the protected branch. For 12 programs every known insertion was protected by construction. Programs 50 and 74 also had to retain a win on the branch that could change. All 31 original faults occurred without a default fit. There were 13 `KeyError`, 12 `TypeError` and six `IndexError` events. Nine occurred while reading a planned grasp position or tool transform. An unavailable target is an observable trigger. Its absence need not be the direct cause of each fault.

The 984 screen executions yielded 153 insertions, 800 completed misses and 31 faults. Those rates reflect the deliberate inclusion of a winning layout for every candidate. None of those executions contributes to held-out performance.

## Implications for the test

The registered budget gives 9,520 positions per method, or 47,600 across five deployments before sharing identical programs. The material improvement threshold requires **48 net additional insertions** for Focused relative to Open. The exact test can flip at most 14 independent assignment patterns. Its resolution depends on the number of programs with a nonzero difference. See [the inference note](INFERENCE.md) for the distinction between precision across layouts and evidence across programs.
