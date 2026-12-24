# Can DeepSeek repair a failing robot program?

> [Current setup](../../REPRODUCE.md). In a full checkout, run `python3 lab.py --prepare` and then `cd .git-local/lab`. The instructions below use that directory as the project root.

[Paper](repair.pdf) · [Explore programs, feedback and videos](index.html) · [Results and limits](RESULTS.md) · [Collection record](NOTES.md) · [Reproduce](REPRODUCTION.md)

**It often prevented the exception. In the randomized comparison, it never turned a fault into an insertion.** On ManiSkill `PegInsertionSide-v1`, adding camera availability and the failing expression to ordinary feedback reduced controller faults by **15.20 percentage points**. All four conditions had the same three wins in 3,408 assignments. All three came from one unchanged program.

**One exploratory transfer protected a demonstrated skill.** On a separate panel of 512 new starts, copying a generated perception function into an earlier program removed all 75 observed errors while keeping all nine insertions. [Watch the same start before and after the transfer](transfer/videos/kept.mp4). All previously faulting starts still missed.

**A smaller edit did turn two faults into insertions in a separate test.** On [2,048 new starts for a selected program](confirmation/README.md), replacing perception alone cleared all 296 exceptions. It kept 14 of 15 original wins. Losing one meant it failed the requirement to preserve every win. Compare [a recovery](confirmation/videos/replication-0754.mp4) with [the lost win](confirmation/videos/replication-1002.mp4).

## One attempt per condition

DeepSeek Flash generated 600 new Panda arm programs. The [registered eligibility rule](PROTOCOL.md) identified 48 distinct parents that raised an exception in a generated function. Each received three independent revision attempts in random order. The entire comparison used **744 model calls**. No human wrote a new motion, edited a reply or chose the winner of a comparison.

* **Masked** retained the failed outcome and omitted the error class and line number.
* **Ordinary** used the existing feedback including that class and line.
* **Context** added an excerpt of the offending line and four availability flags from the public camera frame.

A change qualified for use only if it reduced faults on the eight initial challenges and kept every original insertion on the same layout. Otherwise the system used the parent. Every selected parent had zero challenge wins. We [froze all decisions](../../../engineering/recovery/deployment.json) before testing on 71 new layouts, identical across parents and conditions.

| Program used on new layouts | Edits used / 48 | Faults / 3,408 | Insertions / 3,408 |
|---|---:|---:|---:|
| Unchanged parent | — | 1,660 | 3 |
| Masked | 4 | 1,519 | 3 |
| Ordinary | 4 | 1,453 | 3 |
| Context | 29 | 935 | 3 |

The **primary comparison** of context with ordinary feedback was 0.00 percentage points in native success. Every parent tied. The sample provides little information about plausible improvements on new programs. The secondary fault reduction has a descriptive 95% interval of 5.08 to 25.73 percentage points when resampling parents and layouts. All 725 faults cleared by context became misses at the 100-command limit. These paired totals describe one set of model calls on one task.

[Watch a cleared exception](videos/01-context.mp4) or [a rejected change that inserted](videos/02-masked.mp4). That rejected edit improved two previous misses. Its original exceptions persisted. The [approach diagnostic](GEOMETRY.md) checks peg positions against the task's insertion region using saved commands. No private positions or milestones informed selection.

## Three follow-ups with the same model replies

These studies used extra simulator time. They have separate decisions, starts and denominators. They do not change the original result.

| Question | How we tested it | Finding |
|---|---|---|
| [Could a smaller change suffice?](subsets/README.md) | Recombined whole functions, screened 1,430 additional programs and compared choices on 64 new starts. | All 37 accepted full edits had a smaller alternative that did as well on the eight challenges. Smaller context changes had fewer faults and fewer lifts on new starts. |
| [Could an edit protect an existing win?](transfer/README.md) | Transferred generated functions into two earlier programs with a win and an exception in validation. Evaluated the locked choices on 512 new starts. | One perception transfer kept 9/9 insertions and cleared 75/75 faults. Nothing passed on the second program. |
| [Did one apparent repair hold up?](confirmation/README.md) | Froze four variants for the one parent whose edits kept a win and cleared every fault on the 64-start panel. Tested them on 2,048 new starts. | Perception alone gained two insertions and lost one. The full rewrite lost 11 of 15 original wins. |

**What to test next.** Both recovered insertions occurred when only the alternate opening estimate was available. The lost win occurred when both estimates were present. In a future trial, ask the agent to change only the missing-estimate branch, then check whether it keeps already successful motions and converts more errors to insertions. The function tested here also changed grasp initialization. The [camera comparison](confirmation/README.md#when-did-the-target-estimates-differ) cannot isolate the cause.

## Check the evidence

Read the [timeline and budgets](NOTES.md) and [table guide](TABLES.md) to trace a decision back to its original prompts and outcomes. All four studies have [standard-library checks](REPRODUCTION.md). The full Git history adds raw simulator journals and separate four-worker repeats. Model calls are never repeated for verification.

From the repository root or the parent of the extracted `recovery` folder, use Python 3.12 to verify all four studies at once. The command checks each protocol against its registration and runs the seven portable analyses.

```sh
python3 -I -S recovery/review.py
```

To inspect one part in detail, use its individual command.

```sh
python3 -I -S recovery/check.py
python3 -I -S recovery/distance_check.py
python3 -I -S recovery/subsets/check.py
python3 -I -S recovery/transfer/check.py
python3 -I -S recovery/confirmation/check.py
python3 -I -S recovery/confirmation/trajectories.py
python3 -I -S recovery/confirmation/approach.py
```

Keep all three video directories in place when opening [the viewer](index.html) offline. Treat the archived model replies as untrusted text. Only the isolated simulator runner executes generated programs.
