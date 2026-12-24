# Where should a robot repair run?

[Paper](branch.pdf) · [Interactive comparison](index.html) · [Results by program](RESULTS.md) · [One fixed edit](case/README.md) · [What the agent wrote](GENERATION.md) · [Motion analysis](MOTION.md) · [Costs](COSTS.md) · [Reproduction](REPRODUCTION.md)

**Branch restriction let DeepSeek remove execution errors and preserve working insertions. It did not improve insertion success in the matched comparison.** On ManiSkill3 `PegInsertionSide-v1`, 14 programs faced 680 common unseen layouts. DeepSeek got four attempts per program with each of two instructions. The parent programs were already capable of insertion and sometimes failed with an exception.

| Deployment on 9,520 starts | Insertions | Errors | Original wins kept with identical motion | Errors converted to wins |
|---|---:|---:|---:|---:|
| Original program | 843 | 701 | 843 | — |
| Open, allow the new perception code everywhere | 844 | 122 | 842 | 0 |
| Focused, ask for a repair on the missing branch and enforce it | 843 | 0 | 843 | 0 |

Focused minus Open was **−0.0105 percentage points**. The 95% descriptive interval was [−0.0679, 0.0000]. Only one program differed in insertion count, so the exact two-sided test gave **p = 1**. The comparison cannot establish equivalence. The [registered](PLAN.md) material target of +0.50 points required 48 net additional wins. We observed one fewer.

## What was restricted?

The controller checks for a default visual estimate of the opening on its first public RGB-D frame. When present, it keeps the original perception function. When absent, it uses the proposed replacement for the whole episode. The choice holds through retries. No human specifies a fallback target. The original grasp, transport and placement functions remain byte-identical. See the [assembler](../../../engineering/guard/branch.py) and [matched request instructions](../../../engineering/guard/requests.py).

We also placed the selected Open edit behind the guard (**Post**) and allowed selection among guarded versions of the same four replies (**Wrapped**). The choices always agreed. Both variants scored 843 wins with 122 errors. The switch itself [blocked the one extra Open insertion](videos/0021-0456.mp4). The additional 122 errors cleared by Focused came from three programs that had no qualifying Open edit.

**The distinction between protected and editable starts matters.** The guard protected 802 of the original 843 wins automatically. The 41 on the editable branch spanned ten parents, and Focused preserved their complete motions too. All 701 original errors became completed misses. The resulting programs took 47,473 extra commands. On the 701 starts with errors, [137 got closer over the same number of commands](MOTION.md). None reached the required insertion depth.

## What happened to the earlier candidate?

On a separate set of **8,192** new layouts, the [previously selected change](case/README.md) passed every fixed-case requirement. Unrestricted, it gained two wins and lost two. Guarded, it kept all 64 originals with identical motion, added the same two insertions and cleared all 1,167 exceptions. Watch a [recovered insertion](case/videos/0170-4972.mp4), a [prevented loss](case/videos/0170-0383.mp4) and a [cleared fault that still missed](case/videos/0170-0001.mp4). This program motivated the experiment. Its family was excluded from the new proposal comparison.

![Peg-head distance in three examples. On program 21 the guard missed an Open win. On draft 170 it saved an original win and kept a conversion.](plots/paths.png)

On program 21, select the [minimum at command 100](index.html?study=main&slot=21&layout=456&round=1&arm=open#examples) to see the guarded miss by 0.534 mm. On draft 170, compare [the lost win](index.html?study=case&slot=170&layout=383&clip=2#examples) with [the recovered insertion](index.html?study=case&slot=170&layout=4972&clip=1#examples). The viewer shows the gap by command using measurements taken after scoring.

## Why this matters for autonomous discovery

Every evaluated proposal kept the exact same set of wins on the eight diagnostic starts used for selection. The agent could improve its score by continuing after an exception even if it supplied a poor target. On the 47 unseen layouts with neither a default nor a square estimate, all five deployments had zero insertions across 658 starts. That group accounted for 600 of the original 701 faults.

The next experiment should test whether the agent can **obtain new visual evidence** when both estimates fail. One comparison could let the model propose a short camera motion, then estimate the opening again, against the same budget of stationary repairs. Preserve the existing wins and score actual conversions. Use fresh challenge and assessment layouts, with no simulator coordinates in the prompts. This is a follow-up hypothesis.

## Evidence

* The [plan](PLAN.md), [fixed registration](../../../engineering/guard/case/registration.json) and [new proposal registration](../../../engineering/guard/registration.json) precede their respective collections. The [census correction](CENSUS.md) restored one historical win displaced by an unattempted duplicate before the second registration.
* The [sample](SAMPLE.md), [request order](../../../engineering/guard/pairs.json), [deployment choices](../../../engineering/guard/deployment.json) and [assessment receipt](../../../engineering/guard/assessment.json) separate selection from the test. The [statistical note](INFERENCE.md) explains the assignment test and sources of uncertainty.
* The [generation log](GENERATION.md), [prefix scores](../../../engineering/guard/progress.csv), [paired counts](../../../engineering/guard/results/summary.json) and [shared layouts](../../../engineering/guard/exposure.json) distinguish model calls, physical runs and logical assignments. The [raw evidence](../../../engineering/guard/evidence/) retains public frames, prompts, replies, commands and state hashes.
* We repeated the [fixed case](../../../engineering/guard/case/replication/summary.json) and [new proposal study](../../../engineering/guard/replication/summary.json) from fresh offline checkouts using four workers. **All 60,672 original executions matched** on actions, state hashes and outcomes. All 42 selections were unchanged. The reruns used the stored programs and did not add independent samples.
* Follow the [verification guide](REPRODUCTION.md) for compact checks, original-journal audits, isolated re-execution and a key-free rehearsal.
