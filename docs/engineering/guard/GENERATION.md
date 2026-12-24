# Which changes did the agent actually find?

The clearest difference on the **diagnostic** starts was how often the agent made the program run to completion. Focused found a revision with no faults for all 14 programs in two rounds. Open did so for 11 in four rounds. Across *every* evaluated revision, the same individual starts still ended in insertion. No draft added a win or lost one on these eight-start panels.

These observations use the [screen](../../../engineering/guard/pairs.json) and [deployment decisions](../../../engineering/guard/deployment.json) only. We summarized them before opening the separate assessment. The panels deliberately include a demonstrated success and many missing estimates. The results describe selection pressure on the agent.

## What was paired?

For each of 14 [originals](SAMPLE.md), DeepSeek Flash received four pairs of requests in randomized order. Every pair had the same original program, public challenges and error evidence. Only [the last instruction](../../../engineering/guard/requests.py) changed. Open could replace perception everywhere. For Focused the replacement could run only on a start without a default opening estimate. Every call began from the same parent. The agent never saw another reply or its score.

| Instruction | Called first / second | Valid edits first / second | Prompt tokens | Output tokens | Request time |
|---|---:|---:|---:|---:|---:|
| Open | 29 / 27 | 23 / 22 | 404,636 | 33,771 | 132.08 s |
| Focused | 27 / 29 | 24 / 25 | 404,636 | 36,224 | 133.46 s |

The other 18 replies left the parsed program unchanged. All 112 requests returned, with no retries. One identical definition recurred in program 93 in Open rounds 1 and 2 and Focused round 4. All three kept two diagnostic faults and failed selection. There were 44 distinct parent and definition pairs under Open, 49 under Focused and 92 across both. Counting a call measures cost, even if a response repeated earlier bytes.

## Eligibility of all proposals

Each valid edit had to reduce faults and retain **each** original insertion on its own start. Wrapped applies the guard to the very same Open replies before this decision.

| Rule | Unchanged | No reduction | Lost a win | Eligible | Eligible with no faults | Physical executions |
|---|---:|---:|---:|---:|---:|---:|
| Open | 11 | 11 | 0 | 34 | 30 | 360 |
| Wrapped | 11 | 11 | 0 | 34 | 30 | 360 |
| Focused | 7 | 5 | 0 | 44 | 41 | 392 |

Every row had 448 reserved positions. Wrapped shared the model calls with Open. All 360 outcomes of valid Open edits were identical with and without the guard. On 131 starts with a default target, Wrapped reproduced the original motion every time. Open changed four of those motions, including one insertion that remained a win. On all other 229 starts Wrapped reproduced Open. Focused retained all 143 protected motions across its 49 candidates. A motion match requires identical commands, state hashes and outcome.

Counting repeated faults across the valid candidates, Open cleared 80 of 109, and Focused cleared 98 of 113. Each became a miss. Different numbers of valid replies expose different sets of opportunities. These fractions condition on passing validation.

## Decisions after each round

Each column counts across 14 parents. Values after round zero include the original whenever no proposal qualifies. At each round the [rule](../../../engineering/guard/planning.py) selects more insertions, then fewer faults, then the earliest qualifying reply. Open and Wrapped followed exactly the same trajectory.

| Opportunities per parent | 0 | 1 | 2 | 3 | 4 |
|---|---:|---:|---:|---:|---:|
| Open or Wrapped edits chosen | 0 | 7 | 10 | 11 | 11 |
| Focused edits chosen | 0 | 12 | 14 | 14 | 14 |
| Open or Wrapped faults | 31 | 13 | 9 | 7 | 5 |
| Focused faults | 31 | 5 | 0 | 0 | 0 |
| Insertions for each rule | 18 | 18 | 18 | 18 | 18 |

Open retained the original for programs 117, 76 and 93. All four replies for 117 were unchanged. In the other two cases every changed reply had the original number of faults. For all 11 adopted edits, putting the guard around the selected Open response gave the same program as selecting under the guard. Thus Post and Wrapped coincide on **every** assessment assignment by construction of this sample. Their equality gives no evidence about the benefit of reselecting in a setting where the choices differ.

## What did the code do?

The original perception functions already contained a call to `robot.peg_opening` with `square=True` in all 14 cases. Every valid proposal contained one too. The presence of this call cannot tell us whether it ran on a particular observation or whether a model discovered a useful way to exploit it.

The selected Focused edits show why an execution fault can vanish without a new insertion.

* Program 122 retries the square fit and can copy the estimated frame of the block face to fill the missing target.
* Program 74 can put a guessed opening 12 cm beyond the peg tip along the peg's own axis.
* Program 22 can fall back to the median of the highest points in the base camera cloud. It uses their horizontal coordinates at zero height and catches exceptions in that block.

These are readings of generated source. None of those assignments guarantees that the target frame agrees with the opening. The simulator still scores where the peg goes. The [motion analysis](DIAGNOSTICS.md) distinguishes a changed approach from simply running longer after an error.
